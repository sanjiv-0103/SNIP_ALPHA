import os
from datetime import datetime,timedelta,timezone
from fastapi import HTTPException
from sqlalchemy import select,func
from auth.database import Tenant,User,Role,Authentication,Invitation
from auth.rbac import has_permission
from auth.security import hash_password,create_refresh_token,hash_token
from services.email_service import send_email,render_template
from services.session_service import create_session
from services.audit_service import create_audit
from services.otp_service import is_expired

FRONTEND_URL = os.getenv("FRONTEND_URL","http://localhost:3000")

def lock_tenant(db,tenant_id):
    tenant = db.scalar(select(Tenant).where(
        Tenant.tenant_id==tenant_id
    ).with_for_update().execution_options(populate_existing=True))
    if not tenant or not tenant.is_active:
        raise HTTPException(403,"Workspace inactive")
    return tenant

def check_permission(session,role,db):
    if not has_permission(session,f"users.create.{role.lower()}",db):
        raise HTTPException(403,"Insufficient permissions")

def check_existing_user(db,email):
    user = db.scalar(select(User).where(
        User.email==email
    ))
    if user:
        raise HTTPException(409,"Email already registered")

def check_limit(db,tenant_id,email,now):
    count = db.scalar(select(func.count()).select_from(Invitation).where(
        Invitation.tenant_id==tenant_id,
        Invitation.email==email,
        Invitation.created_at>=now-timedelta(days=1)
    ))
    if count>=6:
        raise HTTPException(429,"Daily invitation limit exceeded")

def get_invitation(db,invitation_id,tenant_id):
    invitation = db.scalar(select(Invitation).where(
        Invitation.invitation_id==invitation_id,
        Invitation.tenant_id==tenant_id
    ).with_for_update())
    if not invitation:
        raise HTTPException(404,"Invitation not found")
    return invitation

def get_role(db,invitation):
    role = db.scalar(select(Role).where(
        Role.role_id==invitation.role_id,
        Role.tenant_id==invitation.tenant_id
    ))
    if not role or role.role_name=="ADMIN":
        raise HTTPException(400,"Invalid assigned role")
    return role

def create_record(db,inviter,name,email,role_id,hours,note):
    now = datetime.now(timezone.utc)
    token = create_refresh_token()
    invitation = Invitation(
        tenant_id=inviter.tenant_id,
        invited_by=inviter.user_id,
        full_name=name,
        email=email,
        role_id=role_id,
        token_hash=hash_token(token),
        personal_note=note,
        created_at=now,
        expires_at=now+timedelta(hours=hours)
    )
    db.add(invitation)
    db.flush()
    return invitation,token

def deliver_invitation(invitation,inviter,role,token,hours):
    url = f"{FRONTEND_URL.rstrip('/')}/accept-invite?token={token}"

    html = render_template(
        "invitation.html",
        first_name=invitation.full_name.split()[0],
        workspace_name=inviter.tenant.tenant_name,
        inviter_name=inviter.user_name,
        inviter_role=inviter.role.role_name,
        role=role,
        email=invitation.email,
        personal_note=invitation.personal_note or "",
        invite_url=url,
        expires_at=invitation.expires_at.astimezone(timezone.utc).strftime("%Y-%m-%d %H:%M UTC")
    )

    try:
        result = send_email(
            invitation.email,
            "SNIP_ALPHA Workspace Invitation",
            f"Accept your invitation here: {url}",
            html
        )
    except RuntimeError:
        raise HTTPException(503,detail={
            "message":"Invitation saved. Email delivery failed.",
            "invitation_id":invitation.invitation_id
        })

    return {
        "message":"Invitation email submitted" if result["status"]=="sent" else "Invitation saved in mock mode",
        "invitation_id":invitation.invitation_id,
        "expires_in_hours":hours
    }

def create_invitation(data,session,db):
    inviter = session.user
    tenant_id = inviter.tenant_id
    email = str(data.email).lower()

    check_permission(session,data.role,db)

    lock_tenant(db,tenant_id)
    check_existing_user(db,email)

    now = datetime.now(timezone.utc)
    check_limit(db,tenant_id,email,now)

    pending = db.scalar(select(Invitation).where(
        Invitation.tenant_id==tenant_id,
        Invitation.email==email,
        Invitation.accepted_at.is_(None),
        Invitation.revoked_at.is_(None),
        Invitation.expires_at>now
    ).limit(1))

    if pending:
        raise HTTPException(409,"Invitation already pending")

    role = db.scalar(select(Role).where(
        Role.tenant_id==tenant_id,
        Role.role_name==data.role
    ))

    if not role:
        raise HTTPException(400,"Invalid role")

    invitation,token = create_record(
        db,inviter,data.full_name,email,role.role_id,
        data.expires_in_hours,data.personal_note
    )

    create_audit(db,tenant_id,inviter.user_id,
                 "INVITATION_CREATED",reason=email)
    db.commit()

    return deliver_invitation(
        invitation,inviter,data.role,token,data.expires_in_hours
    )

def accept_invitation(data,db):
    hashed = hash_token(data.invitation_token.get_secret_value())

    invitation = db.scalar(select(Invitation).where(
        Invitation.token_hash==hashed
    ))

    if not invitation:
        raise HTTPException(400,"Invalid invitation")

    tenant = lock_tenant(db,invitation.tenant_id)

    invitation = db.scalar(select(Invitation).where(
        Invitation.token_hash==hashed
    ).with_for_update().execution_options(populate_existing=True))

    if not invitation:
        raise HTTPException(400,"Invalid invitation")

    now = datetime.now(timezone.utc)

    if invitation.revoked_at and invitation.revoked_reason=="Replaced by new invitation":
        raise HTTPException(400,"Invitation already replaced")
    if invitation.revoked_at:
        raise HTTPException(400,"Invitation revoked")
    if invitation.accepted_at:
        raise HTTPException(400,"Invitation already used")
    if is_expired(invitation.expires_at):
        raise HTTPException(400,"Invitation expired")

    check_existing_user(db,invitation.email)

    password = data.password.get_secret_value()

    if password!=data.confirm_password.get_secret_value():
        raise HTTPException(400,"Passwords do not match")

    restricted = invitation.full_name.lower().split()
    restricted.extend(tenant.tenant_name.lower().split())

    if any(len(word)>=3 and word in password.lower() for word in restricted):
        raise HTTPException(400,"Password must not contain name or workspace name")

    role = get_role(db,invitation)

    user = User(
        user_name=invitation.full_name,
        email=invitation.email,
        tenant_id=tenant.tenant_id,
        role_id=role.role_id,
        is_active=True,
        email_verified_at=now
    )
    db.add(user)
    db.flush()

    db.add(Authentication(
        user_id=user.user_id,
        hashed_pass=hash_password(password),
        password_changed_at=now
    ))

    invitation.accepted_at = now
    tokens = create_session(user,db)

    create_audit(
        db,tenant.tenant_id,user.user_id,
        "INVITATION_ACCEPTED",target_user_id=user.user_id
    )
    db.commit()

    return {
        "message":"Invitation accepted successfully",
        "user_id":user.user_id,
        "tenant_id":user.tenant_id,
        "role":role.role_name,
        "next_step":"HOME",
        **tokens
    }

def resend_invitation(data,session,db):
    inviter = session.user
    tenant_id = inviter.tenant_id

    lock_tenant(db,tenant_id)
    old = get_invitation(db,data.invitation_id,tenant_id)
    role = get_role(db,old)
    check_permission(session,role.role_name,db)

    if old.accepted_at or old.revoked_at:
        raise HTTPException(400,"Invitation already used or revoked")

    check_existing_user(db,old.email)

    now = datetime.now(timezone.utc)
    check_limit(db,tenant_id,old.email,now)

    hours = round((old.expires_at-old.created_at).total_seconds()/3600)

    if hours not in (24,48,168):
        raise HTTPException(400,"Invalid invitation duration")

    pending = db.scalar(select(Invitation).where(
        Invitation.tenant_id==tenant_id,
        Invitation.email==old.email,
        Invitation.invitation_id!=old.invitation_id,
        Invitation.accepted_at.is_(None),
        Invitation.revoked_at.is_(None),
        Invitation.expires_at>now
    ).limit(1))

    if pending:
        raise HTTPException(409,"Another invitation is already pending")

    old.revoked_at = now
    old.revoked_reason = "Replaced by new invitation"

    invitation,token = create_record(
        db,inviter,old.full_name,old.email,
        old.role_id,hours,old.personal_note
    )

    create_audit(db,tenant_id,inviter.user_id,
                 "INVITATION_RESENT",reason=old.email)
    db.commit()

    return deliver_invitation(
        invitation,inviter,role.role_name,token,hours
    )

def revoke_invitation(data,session,db):
    inviter = session.user
    tenant_id = inviter.tenant_id

    lock_tenant(db,tenant_id)
    invitation = get_invitation(db,data.invitation_id,tenant_id)
    role = get_role(db,invitation)
    check_permission(session,role.role_name,db)

    if invitation.accepted_at or invitation.revoked_at:
        raise HTTPException(400,"Invitation already used or revoked")

    invitation.revoked_at = datetime.now(timezone.utc)
    invitation.revoked_reason = data.reason

    create_audit(
        db,tenant_id,inviter.user_id,
        "INVITATION_REVOKED",
        reason=f"{invitation.email}: {data.reason}"
    )
    db.commit()

    return {"message":"Invitation revoked successfully"}