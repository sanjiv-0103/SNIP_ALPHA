import logging
from datetime import datetime,timezone,timedelta
from fastapi import HTTPException
from sqlalchemy import select,update,func
from auth.database import User,LoginOTP
from services.otp_service import (
    generate_otp,hash_otp,verify_otp,
    otp_expiry,is_expired,attempts_exceeded,OTP_MAX_ATTEMPTS
)
from services.email_service import send_email
from services.authentication_service import validate_account,complete_login
from services.audit_service import create_audit

logger=logging.getLogger("uvicorn.error")

def request_login_otp(data,db):
    email=str(data.email).lower()
    response={"message":"If the account is eligible, a login code will be sent"}

    user=db.scalar(select(User).where(
        User.email==email
    ).with_for_update())

    if not user or not user.email_verified_at:
        return response

    try:
        validate_account(user)
    except HTTPException:
        return response

    now=datetime.now(timezone.utc)

    count=db.scalar(select(func.count()).select_from(LoginOTP).where(
        LoginOTP.user_id==user.user_id,
        LoginOTP.created_at>=now-timedelta(hours=1)
    ))

    if count>=5:
        return response

    db.execute(update(LoginOTP).where(
        LoginOTP.user_id==user.user_id,
        LoginOTP.used_at.is_(None),
        LoginOTP.invalidated_at.is_(None)
    ).values(invalidated_at=now))

    otp=generate_otp()

    record=LoginOTP(
        user_id=user.user_id,
        code_hash=hash_otp(otp,user.user_id,"LOGIN_OTP"),
        expires_at=otp_expiry(),
        failed_attempts=0
    )

    db.add(record)

    create_audit(
        db,user.tenant_id,user.user_id,
        "LOGIN_OTP_REQUESTED",
        target_user_id=user.user_id
    )

    db.commit()

    try:
        result=send_email(
            email,
            "SNIP_ALPHA login code",
            f"Your login code is {otp}. Valid for 10 minutes."
        )
        logger.info("Login OTP delivery status: %s",result.get("status"))
    except RuntimeError:
        logger.error("Login OTP email delivery failed")

    return response

def verify_login_otp(data,db,ip_address=None):
    email=str(data.email).lower()

    user=db.scalar(select(User).where(
        User.email==email
    ).with_for_update())

    if not user or not user.email_verified_at:
        raise HTTPException(401,"Invalid or expired OTP")

    validate_account(user)

    record=db.scalar(select(LoginOTP).where(
        LoginOTP.user_id==user.user_id,
        LoginOTP.used_at.is_(None),
        LoginOTP.invalidated_at.is_(None)
    ).order_by(
        LoginOTP.otp_id.desc()
    ).limit(1).with_for_update())

    if not record or is_expired(record.expires_at):
        raise HTTPException(401,"Invalid or expired OTP")

    if attempts_exceeded(record.failed_attempts):
        raise HTTPException(401,"OTP attempt limit exceeded")

    now=datetime.now(timezone.utc)

    if not verify_otp(
        data.otp,record.code_hash,
        user.user_id,"LOGIN_OTP"
    ):
        record.failed_attempts+=1

        if attempts_exceeded(record.failed_attempts):
            record.invalidated_at=now

        db.commit()
        raise HTTPException(401,"Invalid OTP")

    record.used_at=now

    try:
        return complete_login(
            user,data.mfa_code,"EMAIL_OTP",db,ip_address
        )

    except HTTPException:
        db.rollback()

        # Count failed MFA attempts against this login challenge.
        record=db.scalar(select(LoginOTP).where(
            LoginOTP.otp_id==record.otp_id
        ).with_for_update())

        if record and not record.used_at and not record.invalidated_at:
            record.failed_attempts=min(record.failed_attempts+1,OTP_MAX_ATTEMPTS)

            if attempts_exceeded(record.failed_attempts):
                record.invalidated_at=datetime.now(timezone.utc)

            db.commit()

        raise