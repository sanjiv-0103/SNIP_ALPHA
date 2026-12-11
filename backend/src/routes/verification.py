from sqlalchemy import update,func
from datetime import timedelta
from services.otp_service import generate_otp,hash_otp,otp_expiry
from services.email_service import send_email,render_template
from datetime import datetime,timezone
from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from auth.database import get_db,User,Tenant,EmailVerification
from schemas.verification import VerifyEmailRequest,ResendOTPRequest
from services.otp_service import verify_otp,is_expired,attempts_exceeded

router = APIRouter(prefix="/auth",tags=["Verification"])

@router.post("/verify-email")
def verify_email(data:VerifyEmailRequest,db:Session=Depends(get_db)):
    email = str(data.email).lower()
    user = db.scalar(select(User).where(
        User.email==email
    ).with_for_update())

    if not user or user.role.role_name!="ADMIN":
        raise HTTPException(status_code=400,detail="Invalid verification request")

    if user.email_verified_at:
        raise HTTPException(status_code=409,detail="Email already verified")

    verification = db.scalar(select(EmailVerification).where(
        EmailVerification.user_id==user.user_id,
        EmailVerification.verified_at.is_(None),
        EmailVerification.invalidated_at.is_(None)
    ).order_by(
        EmailVerification.verification_id.desc()
    ).limit(1).with_for_update())

    if not verification or is_expired(verification.expires_at):
        raise HTTPException(status_code=400,detail="Invalid or expired OTP")

    if attempts_exceeded(verification.failed_attempts):
        raise HTTPException(status_code=400,detail="OTP attempt limit exceeded")

    now = datetime.now(timezone.utc)

    if not verify_otp(data.otp,verification.code_hash,user.user_id,"EMAIL_VERIFICATION"):
        verification.failed_attempts += 1

        if attempts_exceeded(verification.failed_attempts):
            verification.invalidated_at = now

        db.commit()
        raise HTTPException(status_code=400,detail="Invalid OTP")

    verification.verified_at = now
    user.email_verified_at = now

    db.commit()

    return {
        "message":"Email verified successfully",
        "next_step":"SETUP_MFA"
    }

@router.post("/resend-verification")
def resend_verification(data:ResendOTPRequest,db:Session=Depends(get_db)):
    email = str(data.email).lower()
    response = {"message":"If verification is pending, a new code will be sent"}
    user = db.scalar(select(User).where(
        User.email==email
    ).with_for_update())
    if not user or user.email_verified_at or user.role.role_name!="ADMIN":
        return response
    now = datetime.now(timezone.utc)
    count = db.scalar(select(func.count()).select_from(EmailVerification).where(
        EmailVerification.user_id==user.user_id,
        EmailVerification.created_at>=now-timedelta(hours=1)
    ))
    if count>=5:
        return response
    db.execute(update(EmailVerification).where(
        EmailVerification.user_id==user.user_id,
        EmailVerification.verified_at.is_(None),
        EmailVerification.invalidated_at.is_(None)
    ).values(invalidated_at=now))
    otp = generate_otp()
    verification = EmailVerification(
        user_id=user.user_id,
        code_hash=hash_otp(otp,user.user_id,"EMAIL_VERIFICATION"),
        expires_at=otp_expiry(),
        failed_attempts=0
    )
    db.add(verification)
    html = render_template(
        "email_otp.html",
        first_name=user.user_name.split()[0],
        workspace_name=user.tenant.tenant_name,
        otp_code=otp
    )
    db.commit()
    try:
        send_email(
            email,
            "SNIP_ALPHA verification code",
            f"Your verification code is {otp}. Valid for 10 minutes.",
            html
        )
    except RuntimeError:
        pass
    return response