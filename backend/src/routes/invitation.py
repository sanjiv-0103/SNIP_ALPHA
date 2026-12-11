from auth.rbac import require_role,has_permission
from datetime import datetime,timedelta,timezone
from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from auth.database import get_db,Tenant,User,Role,Authentication,AuthSession,Invitation
from auth.dependencies import get_current_session
from auth.security import create_refresh_token,hash_token,hash_password
from schemas.invitation import InviteRequest,InviteResponse,AcceptInviteRequest,AcceptInviteResponse

router = APIRouter(prefix="/auth",tags=["Authentication"])

@router.post("/invite",response_model=InviteResponse,status_code=201)
def invite(data:InviteRequest,session:AuthSession=Depends(require_role("ADMIN","COORDINATOR")),db:Session=Depends(get_db)):
    inviter = session.user
    permission = f"users.create.{data.role.lower()}"
    if not has_permission(session,permission,db):
        raise HTTPException(status_code=403,detail="Insufficient permissions to invite this role")
    email = str(data.email).lower()
    domain = email.rsplit("@",1)[1]
    if domain!=inviter.tenant.email_domain:
        raise HTTPException(status_code=400,detail="Email must belong to tenant domain")
    if db.scalar(select(User).where(User.email==email,User.tenant_id==inviter.tenant_id)):
        raise HTTPException(status_code=409,detail="User already exists")
    role = db.scalar(select(Role).where(
        Role.tenant_id==inviter.tenant_id,Role.role_name==data.role
    ))
    if not role:
        raise HTTPException(status_code=400,detail="Invalid role")
    token = create_refresh_token()
    now = datetime.now(timezone.utc)
    invitation = Invitation(
        tenant_id=inviter.tenant_id,
        invited_by=inviter.user_id,
        full_name=data.full_name,
        email=email,
        role_id=role.role_id,
        token_hash=hash_token(token),
        created_at=now,
        expires_at=now+timedelta(hours=48)
    )
    db.add(invitation)
    db.commit()
    return InviteResponse(message="Invitation created successfully",invitation_token=token,expires_in_hours=48)

@router.post("/accept-invite",response_model=AcceptInviteResponse,status_code=201)
def accept_invite(data:AcceptInviteRequest,db:Session=Depends(get_db)):
    token_hash = hash_token(data.invitation_token.get_secret_value())
    invitation = db.scalar(select(Invitation).where(Invitation.token_hash==token_hash).
                           with_for_update()) #lock the invitation to prevent simultaneous acceptance
    now= datetime.now(timezone.utc)
    if not invitation:
        raise HTTPException(status_code=400,detail="Invalid invitation")
    if invitation.accepted_at:
        raise HTTPException(status_code=409,detail="Invitation already accepted")
    if invitation.revoked_at:
        raise HTTPException(status_code=400,detail="Invitation revoked")
    if invitation.expires_at<=now:
        raise HTTPException(status_code=400,detail="Invitation expired")
    tenant = db.get(Tenant,invitation.tenant_id)
    if not tenant or not tenant.is_active:
        raise HTTPException(status_code=403,detail="Tenant is inactive")
    if db.scalar(select(User).where(
        User.email==invitation.email,User.tenant_id==invitation.tenant_id
    )):
        raise HTTPException(status_code=409,detail="User already exists")
    role = db.get(Role,invitation.role_id)
    if not role or role.role_name not in ("COORDINATOR","MEMBER","VIEWER"):
        raise HTTPException(status_code=400,detail="Invalid invitation role")
    hashed = hash_password(data.password.get_secret_value())

    try:
        user = User(
            user_name=invitation.full_name,
            email=invitation.email,
            tenant_id=invitation.tenant_id,
            role_id=invitation.role_id,
            is_active=True
        )
        db.add(user)
        db.flush()

        auth = Authentication(
            user_id=user.user_id,
            hashed_pass=hashed,
            is_temporary_password=False,
            must_change_password=False
        )
        db.add(auth)
        invitation.accepted_at=now #prevents invitation token reuse

        response = AcceptInviteResponse(
            message="Invitation accepted successfully",
            user_id=user.user_id,
            tenant_id=user.tenant_id,
            role=role.role_name,
            next_step="LOGIN"
        )
        db.commit()
        return response

    except IntegrityError:
        db.rollback()
        raise HTTPException(status_code=409,detail="Account creation conflict")
    except Exception:
        db.rollback()
        raise