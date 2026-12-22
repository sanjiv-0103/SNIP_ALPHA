import logging
from sqlalchemy import update,func,select
from datetime import datetime,timezone,timedelta
from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy.orm import Session
from auth.database import get_db,User,Tenant,EmailVerification
from schemas.verification import VerifyEmailRequest,ResendOTPRequest
from services.otp_service import (
    generate_otp,hash_otp,otp_expiry,
    verify_otp,is_expired,attempts_exceeded
)
from services.email_service import render_template
from services.email_delivery_service import enqueue_otp_email

router=APIRouter(prefix="/auth",tags=["Verification"])
logger=logging.getLogger("uvicorn.error")

@router.post("/verify-email")
def verify_email(data:VerifyEmailRequest,db:Session=Depends(get_db)):
    email=str(data.email).lower()
    user=db.scalar(select(User).where(
        User.email==email
    ).with_for_update())

    if not user or user.role.role_name!="ADMIN":
        raise HTTPException(400,"Invalid verification request")

    if user.email_verified_at:
        raise HTTPException(409,"Email already verified")

    verification=db.scalar(select(EmailVerification).where(
        EmailVerification.user_id==user.user_id,
        EmailVerification.verified_at.is_(None),
        EmailVerification.invalidated_at.is_(None)
    ).order_by(
        EmailVerification.verification_id.desc()
    ).limit(1).with_for_update())

    if not verification or is_expired(verification.expires_at):
        raise HTTPException(400,"Invalid or expired OTP")

    if attempts_exceeded(verification.failed_attempts):
        raise HTTPException(400,"OTP attempt limit exceeded")

    now=datetime.now(timezone.utc)

    if not verify_otp(data.otp,verification.code_hash,user.user_id,"EMAIL_VERIFICATION"):
        verification.failed_attempts+=1

        if attempts_exceeded(verification.failed_attempts):
            verification.invalidated_at=now

        db.commit()
        raise HTTPException(400,"Invalid OTP")

    verification.verified_at=now
    user.email_verified_at=now
    user.is_active=True
    user.tenant.is_active=True
    user.tenant.verified_at=now
    db.commit()

    return {
        "message":"Email verified successfully",
        "next_step":"LOGIN"
    }

@router.post("/resend-verification")
def resend_verification(data:ResendOTPRequest,db:Session=Depends(get_db)):
    email=str(data.email).lower()
    response={"message":"If verification is pending, a new code will be sent"}
    user=db.scalar(select(User).where(
        User.email==email
    ).with_for_update())
    if not user or user.email_verified_at or user.role.role_name!="ADMIN":
        logger.info("Verification resend skipped: account ineligible")
        return response
    now=datetime.now(timezone.utc)

    count=db.scalar(select(func.count()).select_from(EmailVerification).where(
        EmailVerification.user_id==user.user_id,
        EmailVerification.created_at>=now-timedelta(hours=1)
    ))
    if count>=5:
        logger.warning("Verification resend rate limit reached")
        return response
    db.execute(update(EmailVerification).where(
        EmailVerification.user_id==user.user_id,
        EmailVerification.verified_at.is_(None),
        EmailVerification.invalidated_at.is_(None)
    ).values(invalidated_at=now))

    otp=generate_otp()

    verification=EmailVerification(
        user_id=user.user_id,
        code_hash=hash_otp(otp,user.user_id,"EMAIL_VERIFICATION"),
        expires_at=otp_expiry(),
        failed_attempts=0
    )
    db.add(verification)

    html=render_template(
        "email_otp.html",
        first_name=user.user_name.split()[0],
        workspace_name=user.tenant.tenant_name,
        otp_code=otp
    )

    db.commit()

    logger.info("Verification OTP record created")

    try:
        enqueue_otp_email(
            db,
            user,
            f"email-verification:{verification.verification_id}",
            {
                "to_email":email,
                "subject":"SNIP_ALPHA verification code",
                "body":f"Your verification code is {otp}. Valid for 10 minutes.",
                "html_body":html,
            },
        )
    except RuntimeError:
        logger.exception("Verification OTP could not be queued")
    return response