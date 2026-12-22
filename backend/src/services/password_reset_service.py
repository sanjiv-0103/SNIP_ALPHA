import os
from datetime import datetime,timedelta,timezone
from fastapi import HTTPException
from sqlalchemy import select,update,func
from auth.database import User,PasswordResetToken,AuthSession,RefreshToken
from auth.security import hash_password,hash_token,create_refresh_token
from services.authentication_service import find_user
from services.otp_service import (
    generate_otp,hash_otp,verify_otp,is_expired,attempts_exceeded,OTP_MAX_ATTEMPTS
)
from services.email_service import send_email,render_template
from services.email_delivery_service import enqueue_otp_email
from services.audit_service import create_audit

FRONTEND_URL=os.getenv("FRONTEND_URL","http://localhost:3000")
GENERIC_RESPONSE={
    "message":"If your account is eligible, recovery instructions will be sent"
}

def get_user(email,db):
    user=find_user(email,db)
    if not user:
        return None

    return db.scalar(select(User).where(
        User.user_id==user.user_id
    ).with_for_update().execution_options(populate_existing=True))

def eligible(user):
    return bool(user and user.is_active and user.tenant.is_active and user.email_verified_at and user.authentication)

def invalidate_tokens(db,user_id,now):
    db.execute(update(PasswordResetToken).where(
        PasswordResetToken.user_id==user_id,
        PasswordResetToken.used_at.is_(None),
        PasswordResetToken.invalidated_at.is_(None)
    ).values(invalidated_at=now))

def deliver_reset(user,token,reset_type,db=None,record=None):
    name=user.user_name.split()[0]
    workspace=user.tenant.tenant_name

    if reset_type=="OTP":
        html=render_template(
            "password_reset_otp.html",
            first_name=name,
            workspace_name=workspace,
            otp_code=token
        )
        body=f"Your password reset code is {token}. Valid for 10 minutes."
    else:
        url=f"{FRONTEND_URL.rstrip('/')}/reset-password?token={token}"
        html=render_template(
            "password_reset_link.html",
            first_name=name,
            workspace_name=workspace,
            reset_url=url
        )
        body=f"Reset your password here: {url}. Valid for 30 minutes."

    if reset_type=="OTP":
        if db is None or record is None:
            raise RuntimeError("OTP email delivery requires a persisted reset request")
        return enqueue_otp_email(
            db,
            user,
            f"password-reset:{record.reset_id}",
            {
                "to_email":user.email,
                "subject":"SNIP_ALPHA Password Reset",
                "body":body,
                "html_body":html,
            },
        )
    return send_email(user.email,"SNIP_ALPHA Password Reset",body,html)

def request_reset(data,db):
    user=get_user(data.email,db)

    if not eligible(user):
        return GENERIC_RESPONSE

    now=datetime.now(timezone.utc)

    count=db.scalar(select(func.count()).select_from(
        PasswordResetToken
    ).where(
        PasswordResetToken.user_id==user.user_id,
        PasswordResetToken.created_at>=now-timedelta(hours=1)
    ))

    if count>=3:
        return GENERIC_RESPONSE

    invalidate_tokens(db,user.user_id,now)

    if data.reset_type=="OTP":
        token =generate_otp()
        hashed= hash_otp(token,user.user_id,"PASSWORD_RESET")
        minutes= 10
    else:
        token=create_refresh_token()
        hashed=hash_token(token)
        minutes=30

    record=PasswordResetToken(
        user_id=user.user_id,
        reset_type=data.reset_type,
        token_hash=hashed,
        failed_attempts=0,
        created_at=now,
        expires_at=now+timedelta(minutes=minutes)
    )

    db.add(record)

    create_audit(
        db,user.tenant_id,None,
        "PASSWORD_RESET_REQUESTED",
        target_user_id=user.user_id,
        reason=data.reset_type
    )

    db.commit()

    try:
        deliver_reset(user,token,data.reset_type,db,record)
    except RuntimeError:
        create_audit(
            db,user.tenant_id,None,
            "PASSWORD_RESET_DELIVERY_FAILED",
            target_user_id=user.user_id
        )
        db.commit()

    return GENERIC_RESPONSE

def reset_password(data,db):
    user=get_user(data.email,db)

    if not eligible(user):
        raise HTTPException(400,"Invalid or expired reset credential")

    now=datetime.now(timezone.utc)

    record= db.scalar(select(PasswordResetToken).where(
        PasswordResetToken.user_id==user.user_id,
        PasswordResetToken.reset_type==data.reset_type,
        PasswordResetToken.used_at.is_(None),
        PasswordResetToken.invalidated_at.is_(None)
    ).order_by(
        PasswordResetToken.reset_id.desc()
    ).limit(1).with_for_update())

    if not record or is_expired(record.expires_at) or attempts_exceeded(record.failed_attempts):
        raise HTTPException(400,"Invalid or expired reset credential")

    token=data.token.get_secret_value()

    if data.reset_type=="OTP":
        valid=verify_otp(
            token,record.token_hash,user.user_id,"PASSWORD_RESET"
        )
    else:
        valid=hash_token(token)==record.token_hash

    if not valid:
        record.failed_attempts+=1

        if attempts_exceeded(record.failed_attempts):
            record.invalidated_at=now

        create_audit(
            db,user.tenant_id,None,
            "PASSWORD_RESET_FAILED",
            target_user_id=user.user_id
        )
        db.commit()
        raise HTTPException(400,"Invalid or expired reset credential")

    password=data.new_password.get_secret_value()

    if password != data.confirm_password.get_secret_value():
        raise HTTPException(400,"Passwords do not match")

    restricted=user.user_name.lower().split()
    restricted.extend(user.tenant.tenant_name.lower().split())

    if any(len(word)>=3 and word in password.lower() for word in restricted):
        raise HTTPException(400,"Password must not contain name or workspace name")

    auth=user.authentication
    auth.hashed_pass=hash_password(password)
    auth.password_changed_at=now
    auth.credential_version+=1
    auth.must_change_password=False
    auth.is_temporary_password=False
    auth.password_expires_at=None

    record.used_at = now
    db.flush()

    invalidate_tokens(db,user.user_id,now)

    sessions = select(AuthSession.session_id).where(
        AuthSession.user_id==user.user_id
    )

    db.execute(update(RefreshToken).where(
        RefreshToken.session_id.in_(sessions),
        RefreshToken.revoked_at.is_(None)
    ).values(revoked_at=now))

    db.execute(update(AuthSession).where(
        AuthSession.user_id==user.user_id,
        AuthSession.revoked_at.is_(None)
    ).values(revoked_at=now))

    create_audit(
        db,user.tenant_id,user.user_id,
        "PASSWORD_RESET_SUCCESS",
        target_user_id=user.user_id,
        reason=data.reset_type
    )

    db.commit()

    return {
        "message":"Password reset successfully",
        "next_step":"LOGIN"
    }