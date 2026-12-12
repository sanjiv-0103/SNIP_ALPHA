from fastapi import HTTPException
from sqlalchemy.orm import Session
from sqlalchemy.exc import IntegrityError
from auth.database import User,OAuthAccount
from config.settings import VALID_ISSUERS
from services.audit_service import create_audit
from services.authentication_service import complete_login

def google_identity(claims):
    issuer=claims.get("iss")
    subject=claims.get("sub")
    email=claims.get("email")
    if issuer not in VALID_ISSUERS:
        raise HTTPException(400,"Invalid Google issuer")
    if not isinstance(subject,str) or not subject or len(subject)>255:
        raise HTTPException(400,"Invalid Google subject")
    if not isinstance(email,str) or not email or len(email)>254:
        raise HTTPException(400,"Invalid Google email")
    if claims.get("email_verified") is not True:
        raise HTTPException(403,"Google email is not verified")
    return {
        "issuer":"https://accounts.google.com",
        "subject":subject,
        "email":email.strip().lower()
    }

def find_google_user(claims,db:Session):
    identity=google_identity(claims)

    account=db.query(OAuthAccount).filter_by(
        issuer=identity["issuer"],
        subject=identity["subject"],
        provider="google"
    ).first()
    if not account:
        raise HTTPException(403,"Google account is not linked")
    return account.user

def link_google_account(user:User,claims,db:Session):
    identity=google_identity(claims)

    if not user.is_active or not user.tenant.is_active:
        raise HTTPException(403,"Account or workspace is inactive")
    if not user.email_verified_at:
        raise HTTPException(403,"Verify your workspace email first")
    if identity["email"]!=user.email.lower():
        raise HTTPException(403,"Google email must match workspace email")
    existing=db.query(OAuthAccount).filter_by(
        issuer=identity["issuer"],
        subject=identity["subject"]
    ).first()
    if existing:
        if existing.user_id==user.user_id:
            return {"message":"Google account already linked"}
        raise HTTPException(409,"Google account cannot be linked")
    linked=db.query(OAuthAccount).filter_by(
        user_id=user.user_id,
        provider="google"
    ).first()
    if linked:
        raise HTTPException(409,"User already has a linked Google account")
    account=OAuthAccount(
        user_id=user.user_id,
        provider="google",
        issuer=identity["issuer"],
        subject=identity["subject"],
        email=identity["email"]
    )

    try:
        db.add(account)
        create_audit(
            db,
            user.tenant_id,
            user.user_id,
            "GOOGLE_ACCOUNT_LINKED",
            target_user_id=user.user_id
        )
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409,"Google account cannot be linked")
    return {"message":"Google account linked successfully"}

def google_login(user,mfa_code,db,ip_address=None,method="GOOGLE"):
    try:
        return complete_login(user,mfa_code,method,db,ip_address)
    except HTTPException as exc:
        db.rollback()
        create_audit(
            db,user.tenant_id,user.user_id,
            "LOGIN_FAILED",
            target_user_id=user.user_id,
            reason=f"{method}: {exc.detail}",
            ip_address=ip_address
        )
        db.commit()
        raise