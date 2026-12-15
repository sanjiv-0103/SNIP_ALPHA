from datetime import datetime,timedelta,timezone
from fastapi import HTTPException
from sqlalchemy import select,update,func
from auth.database import User,Tenant,Role,Invitation,AuthSession,RefreshToken,AuditLog,PasswordResetToken
from auth.dev_auth import password_only_dev_enabled
from auth.security import create_refresh_token,hash_token
from services.audit_service import create_audit
from services.password_reset_service import invalidate_tokens,deliver_reset,eligible
from schemas.admin import UserDetails,UserUpdateRequest

def list_users(session,db):
    tenant_id=session.user.tenant_id
    users=db.scalars(
        select(User).where(User.tenant_id==tenant_id)
    ).all()
    roles=db.scalars(
        select(Role).where(Role.tenant_id==tenant_id)
    ).all()
    role_by_id={role.role_id:role.role_name for role in roles}
    invitations=db.scalars(
        select(Invitation).where(
            Invitation.tenant_id==tenant_id
        ).order_by(
            Invitation.created_at.desc(),
            Invitation.invitation_id.desc()
        )
    ).all()
    now=datetime.now(timezone.utc)
    registered_emails={user.email.lower() for user in users}
    results=[]
    for user in users:
        status="ACTIVE" if user.is_active else "DISABLED"
        results.append(UserDetails(
            user_id=user.user_id,
            invitation_id=None,
            expires_at=None,
            name=user.user_name,
            email=user.email,
            role=role_by_id[user.role_id],
            status=status,
            last_login_at=user.last_login_at,
            created_at=user.created_at
        ))
    latest_by_email={}
    for invitation in invitations:
        email=invitation.email.lower()
        if email not in latest_by_email:
            latest_by_email[email]=invitation
    for email,invitation in latest_by_email.items():
        if invitation.accepted_at is not None or email in registered_emails:
            continue
        if invitation.revoked_at is not None:
            status="INVITE_REVOKED"
        else:
            expires_at=invitation.expires_at
            if expires_at.tzinfo is None:
                expires_at=expires_at.replace(tzinfo=timezone.utc)
            else:
                expires_at=expires_at.astimezone(timezone.utc)
            if expires_at<=now:
                status="INVITE_EXPIRED"
            else:
                status="INVITE_SENT"
        results.append(UserDetails(
            user_id=None,
            invitation_id=invitation.invitation_id,
            expires_at=invitation.expires_at,
            name=invitation.full_name,
            email=invitation.email,
            role=role_by_id[invitation.role_id],
            status=status,
            last_login_at=None,
            created_at=invitation.created_at
        ))
    return results

def send_reset_link(user_id,session,db):
    actor=session.user
    user=db.scalar(select(User).where(
        User.user_id==user_id,
        User.tenant_id==actor.tenant_id
    ).with_for_update())
    if not user:
        raise HTTPException(404,"User not found")
    if not eligible(user):
        raise HTTPException(400,"User not eligible for password reset")
    now=datetime.now(timezone.utc)
    count=db.scalar(select(func.count()).select_from(
        PasswordResetToken
    ).where(
        PasswordResetToken.user_id==user.user_id,
        PasswordResetToken.created_at>=now-timedelta(hours=1)
    ))
    if count>=3:
        raise HTTPException(429,"Password reset limit exceeded")
    invalidate_tokens(db,user.user_id,now)
    token=create_refresh_token()
    record=PasswordResetToken(
        user_id=user.user_id,
        reset_type="MAGIC_LINK",
        token_hash=hash_token(token),
        failed_attempts=0,
        created_at=now,
        expires_at=now+timedelta(minutes=30)
    )
    db.add(record)
    create_audit(
        db,actor.tenant_id,actor.user_id,
        "ADMIN_PASSWORD_RESET_REQUESTED",
        target_user_id=user.user_id
    )
    db.commit()
    try:
        deliver_reset(user,token,"LINK")
    except RuntimeError:
        record.invalidated_at=datetime.now(timezone.utc)
        create_audit(
            db,actor.tenant_id,actor.user_id,
            "PASSWORD_RESET_DELIVERY_FAILED",
            target_user_id=user.user_id
        )
        db.commit()
        raise HTTPException(503,"Password reset email delivery failed")
    return {"message":"Password reset link sent successfully"}

def update_user(user_id,data:UserUpdateRequest,session,db):
    actor=session.user
    if user_id==actor.user_id:
        raise HTTPException(400,"You cannot change your own account from this screen")
    user=db.scalar(select(User).where(
        User.user_id==user_id,
        User.tenant_id==actor.tenant_id
    ).with_for_update())
    if not user:
        raise HTTPException(404,"User not found")
    current_role=db.scalar(select(Role).where(
        Role.tenant_id==actor.tenant_id,
        Role.role_id==user.role_id
    ))
    next_role=current_role
    if data.role is not None:
        next_role=db.scalar(select(Role).where(
            Role.tenant_id==actor.tenant_id,
            Role.role_name==data.role
        ))
        if not next_role:
            raise HTTPException(400,"Invalid role")
        if next_role.role_name=="ADMIN" and not password_only_dev_enabled():
            if not user.email_verified_at or not user.mfa or not user.mfa.is_enabled:
                raise HTTPException(400,"Admin must verify email and enable MFA before promotion")
    disabling=data.is_active is False and user.is_active
    demoting=(
        current_role.role_name=="ADMIN"
        and next_role.role_name!="ADMIN"
    )
    leaving_admin=(user.is_active and current_role.role_name=="ADMIN" and (disabling or demoting))
    if leaving_admin:
        active_admins=db.scalar(
            select(func.count(User.user_id))
            .join(Role,(Role.tenant_id==User.tenant_id)&(Role.role_id==User.role_id))
            .where(
                User.tenant_id==actor.tenant_id,
                User.is_active.is_(True),
                Role.role_name=="ADMIN"
            )
        ) or 0
        if active_admins<=1:
            raise HTTPException(409,"At least one active admin is required")
    actions=[]
    if data.role is not None and next_role.role_id!=user.role_id:
        user.role_id=next_role.role_id
        actions.append("USER_ROLE_UPDATED")
    if data.is_active is not None and data.is_active!=user.is_active:
        user.is_active=data.is_active
        actions.append("USER_ENABLED" if user.is_active else "USER_DISABLED")
        if not user.is_active:
            now=datetime.now(timezone.utc)
            db.execute(update(AuthSession).where(
                AuthSession.user_id==user.user_id,
                AuthSession.revoked_at.is_(None)
            ).values(revoked_at=now,last_activity_at=now))
    for action in actions:
        create_audit(
            db,actor.tenant_id,actor.user_id,action,
            target_user_id=user.user_id,
            reason=data.reason
        )
    db.commit()
    return {
        "message":"User updated successfully",
        "user_id":user.user_id,
        "status":"ACTIVE" if user.is_active else "DISABLED"
    }