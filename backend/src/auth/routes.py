from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy import select,update
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from sqlalchemy.dialects.postgresql import insert
from .database import get_db,Tenant,User,Authentication,Role,Permission,RolePermission,PasswordPolicy
from .schemas import RegisterRequest,RegisterResponse
from .security import hash_password
from datetime import datetime,timedelta,timezone
from .database import AuthSession,RefreshToken
from .schemas import LoginRequest,TokenResponse
from .security import verify_password,create_access_token,create_refresh_token,hash_token,DUMMY_HASH,ACCESS_TOKEN_MINUTES,REFRESH_TOKEN_DAYS
import jwt
from fastapi.security import HTTPBearer,HTTPAuthorizationCredentials
from .schemas import UserResponse,RefreshRequest
from .security import decode_access_token
from .database import Invitation
from .schemas import AcceptInviteRequest,AcceptInviteResponse
from .schemas import InviteRequest,InviteResponse

router = APIRouter(prefix="/auth",tags=["Authentication"])
bearer = HTTPBearer(auto_error=False)

MEMBER_PERMISSIONS = [
    "links.create","links.read","links.update.own",
    "links.delete.own","links.stats.read"
]

COORDINATOR_PERMISSIONS = MEMBER_PERMISSIONS + [
    "users.create.member","users.create.viewer","users.read",
    "links.update.any","links.delete.any"
]

ROLE_PERMISSIONS = {
    "ADMIN":COORDINATOR_PERMISSIONS + [
        "users.create.coordinator","users.disable","users.enable",
        "users.reset_password","audit.read","workspace.manage"
    ],
    "COORDINATOR":COORDINATOR_PERMISSIONS,
    "MEMBER":MEMBER_PERMISSIONS,
    "VIEWER":["links.read","links.stats.read"]
}

@router.post("/register",response_model=RegisterResponse,status_code=201)
def register(data:RegisterRequest,db:Session=Depends(get_db)):
    email = str(data.email)
    domain = email.rsplit("@",1)[1]

    if db.scalar(select(Tenant).where(Tenant.email_domain==domain)):
        raise HTTPException(status_code=409,detail="Workspace domain already registered")

    hashed = hash_password(data.password.get_secret_value())

    try:
        tenant = Tenant(tenant_name=data.tenant_name,email_domain=domain,is_active=True)
        db.add(tenant)
        db.flush()

        roles = {}
        for name in ROLE_PERMISSIONS:
            role = Role(tenant_id=tenant.tenant_id,role_name=name)
            db.add(role)
            roles[name] = role
        db.flush()

        names = sorted({p for perms in ROLE_PERMISSIONS.values() for p in perms})
        stmt = insert(Permission).values([{"permission_name":p} for p in names])
        db.execute(stmt.on_conflict_do_nothing(index_elements=["permission_name"]))

        permissions = db.scalars(select(Permission).where(Permission.permission_name.in_(names))).all()
        permission_ids = {p.permission_name:p.permission_id for p in permissions}

        for name,perms in ROLE_PERMISSIONS.items():
            for perm in perms:
                db.add(RolePermission(role_id=roles[name].role_id,permission_id=permission_ids[perm]))

        admin = User(user_name=data.full_name,email=email,tenant_id=tenant.tenant_id,role_id=roles["ADMIN"].role_id,is_active=True)
        db.add(admin)
        db.flush()

        auth = Authentication(user_id=admin.user_id,hashed_pass=hashed,is_temporary_password=False,must_change_password=False)
        policy = PasswordPolicy(tenant_id=tenant.tenant_id,temporary_password_expiry_hours=48,force_password_change=True)

        db.add_all([auth,policy])

        response = RegisterResponse(
            message="Workspace registered successfully",
            tenant_id=tenant.tenant_id,
            user_id=admin.user_id,
            tenant_name=tenant.tenant_name,
            email=email,
            email_domain=domain,
            role="ADMIN",
            is_active=True,
            next_step="LOGIN"
        )

        db.commit()
        return response

    except IntegrityError:
        db.rollback()
        if db.scalar(select(Tenant).where(Tenant.email_domain==domain)):
            raise HTTPException(status_code=409,detail="Workspace domain already registered")
        raise HTTPException(status_code=500,detail="Registration could not be completed")
    except Exception:
        db.rollback()
        raise

@router.post("/login",response_model=TokenResponse)
def login(data:LoginRequest,db:Session=Depends(get_db)):
    email=str(data.email).lower()
    domain=email.rsplit("@",1)[1]
    tenant=db.scalar(select(Tenant).where(Tenant.email_domain==domain))
    user=None

    if tenant:
        user=db.scalar(select(User).where(
            User.email==email,User.tenant_id==tenant.tenant_id
        ))
    auth=user.authentication if user else None
    hashed=auth.hashed_pass if auth else DUMMY_HASH
    valid=verify_password(data.password.get_secret_value(),hashed)

    if not auth or not valid:
        raise HTTPException(status_code=401,detail="Invalid email or password")
    if not tenant.is_active or not user.is_active:
        raise HTTPException(status_code=403,detail="Account is inactive")
    if auth.must_change_password or auth.is_temporary_password:
        raise HTTPException(status_code=403,detail="Password change required")
    now = datetime.now(timezone.utc)
    expires = now+timedelta(days=REFRESH_TOKEN_DAYS)
    try:
        session = AuthSession(user_id=user.user_id,last_activity_at=now,expires_at=expires)
        db.add(session)
        db.flush()
        access = create_access_token(user.user_id,tenant.tenant_id,session.session_id)
        refresh = create_refresh_token()
        token = RefreshToken(session_id=session.session_id,token_hash=hash_token(refresh),expires_at=expires)
        db.add(token)
        user.last_login_at = now
        db.commit()

        return TokenResponse(access_token=access,refresh_token=refresh,expires_in=ACCESS_TOKEN_MINUTES*60)
    except Exception:
        db.rollback()
        raise

def session_valid(session,now):
    if not session or session.revoked_at is not None or session.expires_at<=now:
        return False
    user = session.user
    return bool(user and user.is_active and user.tenant.is_active
        and user.authentication and not user.authentication.must_change_password
        and not user.authentication.is_temporary_password)

def get_current_session(credentials:HTTPAuthorizationCredentials=Depends(bearer),db:Session=Depends(get_db)):
    error = HTTPException(status_code=401,detail="Invalid or expired access token",headers={"WWW-Authenticate":"Bearer"})
    if not credentials:
        raise error
    try:
        payload = decode_access_token(credentials.credentials)
        user_id = int(payload["sub"])
        session_id = int(payload["sid"])
        tenant_id = int(payload["tenant_id"])
    except (jwt.InvalidTokenError,ValueError,TypeError,KeyError):
        raise error
    session = db.get(AuthSession,session_id)
    now = datetime.now(timezone.utc)
    if not session_valid(session,now):
        raise error
    if session.user_id!=user_id or session.user.tenant_id!=tenant_id:
        raise error
    return session

@router.get("/me",response_model=UserResponse)
def me(session:AuthSession=Depends(get_current_session)):
    user = session.user
    return UserResponse(
        user_id=user.user_id,
        user_name=user.user_name,
        email=user.email,
        tenant_id=user.tenant_id,
        role=user.role.role_name
    )

@router.post("/refresh",response_model=TokenResponse)
def refresh(data:RefreshRequest,db:Session=Depends(get_db)):
    hashed = hash_token(data.refresh_token.get_secret_value())
    error = HTTPException(status_code=401,detail="Invalid or expired refresh token")
    session_id = db.scalar(select(RefreshToken.session_id).where(
        RefreshToken.token_hash==hashed
    ))
    if session_id is None:
        raise error
    session = db.scalar(select(AuthSession).where(
        AuthSession.session_id==session_id
    ).with_for_update())
    token = db.scalar(select(RefreshToken).where(
        RefreshToken.token_hash==hashed
    ).with_for_update())
    now = datetime.now(timezone.utc)
    if not token or token.revoked_at is not None or token.expires_at<=now:
        raise error
    if not session_valid(session,now):
        raise error
    try:
        user = session.user
        access = create_access_token(user.user_id,user.tenant_id,session.session_id)
        new_refresh = create_refresh_token()
        token.revoked_at = now
        session.last_activity_at = now

        db.add(RefreshToken(session_id=session.session_id,token_hash=hash_token(new_refresh),expires_at=session.expires_at))
        db.commit()
        return TokenResponse(access_token=access,refresh_token=new_refresh,expires_in=ACCESS_TOKEN_MINUTES*60)

    except Exception:
        db.rollback()
        raise

@router.post("/logout")
def logout(session:AuthSession=Depends(get_current_session),db:Session=Depends(get_db)):
    try:
        session = db.scalar(select(AuthSession).where(AuthSession.session_id==session.session_id).with_for_update().execution_options(populate_existing=True))
        now = datetime.now(timezone.utc)
        if session.revoked_at is None:
            session.revoked_at = now
        db.execute(update(RefreshToken).where(
            RefreshToken.session_id==session.session_id,
            RefreshToken.revoked_at.is_(None)
        ).values(revoked_at=now))
        db.commit()
        return {"message":"Logout successful"}
    except Exception:
        db.rollback()
        raise

@router.post("/invite",response_model=InviteResponse,status_code=201)
def invite(data:InviteRequest,session:AuthSession=Depends(get_current_session),db:Session=Depends(get_db)):
    admin = session.user
    if admin.role.role_name!="ADMIN":
        raise HTTPException(status_code=403,detail="Only Admin can invite users")
    email = str(data.email).lower()
    domain = email.rsplit("@",1)[1]
    if domain!=admin.tenant.email_domain:
        raise HTTPException(status_code=400,detail="Email must belong to tenant domain")
    if db.scalar(select(User).where(User.email==email,User.tenant_id==admin.tenant_id)):
        raise HTTPException(status_code=409,detail="User already exists")
    role = db.scalar(select(Role).where(
        Role.tenant_id==admin.tenant_id,Role.role_name==data.role
    ))
    if not role:
        raise HTTPException(status_code=400,detail="Invalid role")
    token = create_refresh_token()
    now = datetime.now(timezone.utc)
    invitation = Invitation(
        tenant_id=admin.tenant_id,
        invited_by=admin.user_id,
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