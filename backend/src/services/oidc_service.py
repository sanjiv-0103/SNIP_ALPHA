import re
from fastapi import HTTPException
from auth.database import User,UserMFA
from auth.google_oidc import (
    get_google_metadata,
    generate_state,
    generate_nonce,
    generate_pkce,
    build_authorization_url,
    exchange_code,
    get_userinfo,
    validate_userinfo,
    revoke_google_token
)
from auth.token_validator import validate_id_token
from auth.session_manager import (
    create_oidc_transaction,
    consume_oidc_transaction,
    create_oidc_login,
    consume_oidc_login
)
from services.google_auth_service import find_google_user,google_login
from services.authentication_service import validate_account
from config.settings import GOOGLE_OIDC_REDIRECT_URI

def validate_state(state):
    if not state or not re.fullmatch(r"[A-Za-z0-9_-]{43}",state):
        raise HTTPException(400,"Invalid or missing state")

def validate_login_cookies(ticket,binder):
    if not ticket or not binder:
        raise HTTPException(401,"OIDC login required")
    if not binder.isascii():
        raise HTTPException(400,"Invalid OIDC browser session")

async def start_oidc_login():
    metadata=await get_google_metadata()
    state=generate_state()
    nonce=generate_nonce()
    verifier,challenge=generate_pkce()
    binder=create_oidc_transaction(
        state,nonce,verifier,GOOGLE_OIDC_REDIRECT_URI
    )
    url=build_authorization_url(
        metadata,state,nonce,challenge
    )
    return url,state,binder

async def process_oidc_callback(state,binder,code,error,db):
    validate_state(state)

    if not binder or not binder.isascii():
        raise HTTPException(400,"Invalid OIDC browser session")

    tx=consume_oidc_transaction(state,binder)

    if error:
        raise HTTPException(400,"Google authorization denied")
    if not code:
        raise HTTPException(400,"Authorization code missing")

    metadata=await get_google_metadata()

    tokens=await exchange_code(
        metadata,code,
        tx["code_verifier"],
        tx["redirect_uri"]
    )

    claims=await validate_id_token(
        tokens["id_token"],
        tx["nonce"],
        metadata,
        tokens["access_token"]
    )

    userinfo=await get_userinfo(
        metadata,tokens["access_token"]
    )

    identity=validate_userinfo(claims,userinfo)
    user=find_google_user(identity,db)
    validate_account(user)

    mfa=db.query(UserMFA).filter_by(
        user_id=user.user_id
    ).first()

    required=user.role.role_name=="ADMIN" or bool(
        mfa and mfa.is_enabled
    )

    provider_token=tokens.get("refresh_token") or tokens["access_token"]

    ticket,login_binder=create_oidc_login(
        user.user_id,
        user.authentication.credential_version,
        provider_token
    )

    result={
        "message":"Google identity validated successfully",
        "identity_validated":True,
        "mfa_required":required,
        "next_step":"/auth/oidc/complete"
    }

    return result,ticket,login_binder

def complete_oidc_login(ticket,binder,mfa_code,db,ip_address=None):
    validate_login_cookies(ticket,binder)
    tx=consume_oidc_login(ticket,binder)

    user=db.get(User,tx["user_id"])
    if not user:
        raise HTTPException(401,"Invalid user")

    validate_account(user)

    if user.authentication.credential_version!=tx["version"]:
        raise HTTPException(403,"Account credentials changed")

    return google_login(
        user,mfa_code,db,ip_address,
        method="GOOGLE_OIDC"
    )

def cancel_oidc_login(ticket,binder):
    if ticket and binder:
        try:
            consume_oidc_login(ticket,binder)
        except HTTPException:
            pass
    return {"message":"OIDC login cancelled"}

async def revoke_oidc_login(ticket,binder):
    validate_login_cookies(ticket,binder)
    tx=consume_oidc_login(ticket,binder)
    revoked=await revoke_google_token(
        tx["provider_token"]
    )
    return {
        "message":"Google authorization revoked" if revoked else "Provider revocation unsuccessful",
        "provider_revoked":revoked
    }