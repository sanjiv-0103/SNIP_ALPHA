from datetime import datetime,timezone
from auth.database import EmailVerification
from auth.dev_auth import password_only_dev_enabled
from services.otp_service import generate_otp,hash_otp,otp_expiry
from services.email_service import render_template
from services.email_delivery_service import enqueue_otp_email
from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from sqlalchemy.dialects.postgresql import insert
from auth.database import get_db,Tenant,User,Authentication,Role,Permission,RolePermission,PasswordPolicy
from auth.security import hash_password
from schemas.register import RegisterRequest,RegisterResponse

router = APIRouter(prefix="/auth",tags=["Authentication"])
PUBLIC_DOMAINS={
    "gmail.com","googlemail.com",
    "outlook.com","hotmail.com","live.com",
    "yahoo.com","yahoo.co.in","icloud.com","aol.com",
    "proton.me","protonmail.com","rediffmail.com"
}

MEMBER_PERMISSIONS = [
    "links.create","links.read","links.update.own",
    "links.delete.own","links.stats.read"
]

COORDINATOR_PERMISSIONS = MEMBER_PERMISSIONS+[
    "users.create.member","users.create.viewer","users.read",
    "links.update.any","links.delete.any"
]

ROLE_PERMISSIONS = {
    "ADMIN":COORDINATOR_PERMISSIONS+[
        "users.create.coordinator","users.disable","users.enable",
        "users.reset_password","audit.read","workspace.manage"
    ],
    "COORDINATOR":COORDINATOR_PERMISSIONS,
    "MEMBER":MEMBER_PERMISSIONS,
    "VIEWER":["links.read","links.stats.read"]
}

@router.post("/signup",response_model=RegisterResponse,status_code=201)
@router.post("/register",response_model=RegisterResponse,status_code=201)
def register(data:RegisterRequest,db:Session=Depends(get_db)):
    email = str(data.email).lower()
    domain = email.rsplit("@",1)[1]
    password_only_dev=password_only_dev_enabled()
    now=datetime.now(timezone.utc)

    if domain in PUBLIC_DOMAINS:
        raise HTTPException(
            status_code=422,
            detail="Please register using your company email address"
        )
    if db.scalar(select(Tenant).where(Tenant.email_domain==domain)):
        raise HTTPException(
            status_code=409,
            detail="A company already exists for this domain. Ask your admin for an invite."
        )
    if db.scalar(select(User).where(User.email==email)):
        raise HTTPException(status_code=409,detail="Email already registered")

    hashed = hash_password(data.password.get_secret_value())

    try:
        tenant = Tenant(
            tenant_name=data.tenant_name,
            email_domain=domain,
            is_active=password_only_dev,
            verified_at=now if password_only_dev else None
        )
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

        admin = User(
            user_name=data.full_name,
            email=email,
            tenant_id=tenant.tenant_id,
            role_id=roles["ADMIN"].role_id,
            role=roles["ADMIN"],
            is_active=password_only_dev,
            email_verified_at=now if password_only_dev else None
        )
        db.add(admin)
        db.flush()

        auth = Authentication(user_id=admin.user_id,hashed_pass=hashed,is_temporary_password=False,must_change_password=False)
        policy = PasswordPolicy(tenant_id=tenant.tenant_id,temporary_password_expiry_hours=48,force_password_change=True)
        db.add_all([auth,policy])
        otp=None
        if not password_only_dev:
            otp=generate_otp()
            verification=EmailVerification(
                user_id=admin.user_id,
                code_hash=hash_otp(otp,admin.user_id,"EMAIL_VERIFICATION"),
                expires_at=otp_expiry(),
                failed_attempts=0
            )
            db.add(verification)
        response = RegisterResponse(
            message="Workspace registered successfully",
            tenant_id=tenant.tenant_id,
            user_id=admin.user_id,
            tenant_name=tenant.tenant_name,
            email=email,
            email_domain=domain,
            role="ADMIN",
            is_active=password_only_dev,
            next_step="LOGIN" if password_only_dev else "VERIFY_EMAIL"
        )

        html=None
        if not password_only_dev:
            html=render_template(
                "email_otp.html",
                first_name=data.full_name.split()[0],
                workspace_name=data.tenant_name,
                otp_code=otp
            )

        db.commit()

        if password_only_dev:
            return response
        try:
            enqueue_otp_email(
                db,
                admin,
                f"email-verification:{verification.verification_id}",
                {
                    "to_email":email,
                    "subject":"Verify your SNIP_ALPHA email",
                    "body":f"Your verification code is {otp}. It expires in 10 minutes.",
                    "html_body":html,
                },
            )
        except RuntimeError:
            raise HTTPException(
                status_code=503,
                detail="Registration saved. Email delivery failed. Request a new code."
            )

        return response

    except IntegrityError:
        db.rollback()
        if db.scalar(select(Tenant).where(Tenant.email_domain==domain)):
            raise HTTPException(
                status_code=409,
                detail="A company already exists for this domain. Ask your admin for an invite."
            )
        if db.scalar(select(User).where(User.email==email)):
            raise HTTPException(status_code=409,detail="Email already registered")
        raise HTTPException(status_code=500,detail="Registration could not be completed")
    except Exception:
        db.rollback()
        raise