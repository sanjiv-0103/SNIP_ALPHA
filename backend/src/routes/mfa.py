from datetime import datetime,timezone
from fastapi import APIRouter,Depends,HTTPException,Response
from sqlalchemy import select
from sqlalchemy.orm import Session
from auth.database import get_db,User,UserMFA
from auth.security import verify_password,DUMMY_HASH
from schemas.mfa import MFASetupRequest,MFAVerifyRequest
from services.mfa_service import (
    generate_mfa_secret,encrypt_secret,
    decrypt_secret,verify_totp,
    generate_mfa_uri,generate_qr_code
)

router = APIRouter(prefix="/auth",tags=["MFA"])

def get_pending_admin(email,password,db):
    user = db.scalar(select(User).where(
        User.email==str(email).lower()
    ).with_for_update())

    hashed = user.authentication.hashed_pass if user and user.authentication else DUMMY_HASH
    valid = verify_password(password.get_secret_value(),hashed)

    if not user or not valid:
        raise HTTPException(401,"Invalid credentials")

    if user.role.role_name!="ADMIN" or not user.email_verified_at:
        raise HTTPException(403,"Verified Admin account required")

    if user.is_active or user.tenant.is_active:
        raise HTTPException(409,"Account already activated")

    return user

@router.post("/mfa/setup")
def setup_mfa(data:MFASetupRequest,response:Response,db:Session=Depends(get_db)):
    user = get_pending_admin(data.email,data.password,db)
    mfa = db.scalar(select(UserMFA).where(
        UserMFA.user_id==user.user_id
    ))

    if mfa and mfa.is_enabled:
        raise HTTPException(409,"MFA already enabled")

    secret = generate_mfa_secret()

    if not mfa:
        mfa = UserMFA(
            user_id=user.user_id,
            mfa_type="TOTP",
            secret_encrypted=encrypt_secret(secret),
            is_enabled=False
        )
        db.add(mfa)
    else:
        mfa.secret_encrypted = encrypt_secret(secret)

    uri = generate_mfa_uri(secret,user.email)
    qr = generate_qr_code(uri)

    db.commit()
    response.headers["Cache-Control"] = "no-store"

    return {
        "message":"Scan QR code using authenticator",
        "secret":secret,
        "qr_code_base64":qr
    }

@router.post("/mfa/verify")
def enable_mfa(data:MFAVerifyRequest,db:Session=Depends(get_db)):
    user = get_pending_admin(data.email,data.password,db)
    mfa = db.scalar(select(UserMFA).where(
        UserMFA.user_id==user.user_id
    ))

    if not mfa or mfa.is_enabled:
        raise HTTPException(400,"Invalid MFA setup")

    secret = decrypt_secret(mfa.secret_encrypted)

    if not verify_totp(secret,data.code):
        raise HTTPException(400,"Invalid authenticator code")

    now = datetime.now(timezone.utc)

    mfa.is_enabled = True
    mfa.verified_at = now
    user.is_active = True
    user.tenant.is_active = True
    user.tenant.verified_at = now

    db.commit()

    return {
        "message":"MFA enabled and workspace activated",
        "next_step":"LOGIN"
    }