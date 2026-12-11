from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy import select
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

router = APIRouter(prefix="/auth",tags=["Authentication"])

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