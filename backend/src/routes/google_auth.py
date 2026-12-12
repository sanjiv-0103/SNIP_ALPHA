import secrets
import httpx
from html import escape
from fastapi import APIRouter,Request,HTTPException
from fastapi.responses import HTMLResponse,RedirectResponse
from datetime import datetime,timezone
from fastapi import Depends
from fastapi.responses import JSONResponse
from sqlalchemy.orm import Session
from auth.database import AuthSession,get_db
from auth.dependencies import get_current_session,session_valid
from auth.security import verify_password
from auth.session_manager import create_link,consume_link
from schemas.google_auth import GoogleLinkRequest
from services.authentication_service import validate_account,validate_mfa
from services.google_auth_service import link_google_account
from config.settings import GOOGLE_LINK_REDIRECT_URI,OAUTH_TRANSACTION_TTL
from authlib.integrations.starlette_client import OAuth,OAuthError
from config.settings import (
    GOOGLE_CLIENT_ID,
    GOOGLE_CLIENT_SECRET,
    GOOGLE_REDIRECT_URI,
    GOOGLE_DISCOVERY_URL,
    GOOGLE_SCOPES
)
router=APIRouter(prefix="/auth/google",tags=["Google Authentication"])
oauth=OAuth()
oauth.register(
    name="google",
    client_id=GOOGLE_CLIENT_ID,
    client_secret=GOOGLE_CLIENT_SECRET,
    server_metadata_url=GOOGLE_DISCOVERY_URL,
    client_kwargs={"scope":GOOGLE_SCOPES}
)

@router.get("",response_class=HTMLResponse)
def home(request:Request):
    user=request.session.get("google_user")
    if user:
        name=escape(user["name"])
        email=escape(user["email"])
        csrf=escape(request.session["google_csrf"])
        return f"""
        <h1>Welcome to SNIP_ALPHA</h1>
        <p>Hello {name} ({email})!</p>
        <form method="post" action="/auth/google/logout">
            <input type="hidden" name="csrf" value="{csrf}">
            <button type="submit">Logout</button>
        </form>
        """
    return """
    <h1>SNIP_ALPHA</h1>
    <a href="/auth/google/login">Sign in with Google</a>
    """

@router.get("/login")
async def login(request:Request):
    try:
        return await oauth.google.authorize_redirect(
            request,GOOGLE_REDIRECT_URI
        )
    except httpx.HTTPError:
        raise HTTPException(502,"Unable to connect to Google")

@router.get("/callback")
async def callback(request:Request):
    try:
        token=await oauth.google.authorize_access_token(request)
    except OAuthError:
        raise HTTPException(400,"Google authentication failed")
    except httpx.HTTPError:
        raise HTTPException(502,"Google token exchange failed")

    user=token.get("userinfo")
    if not user or not user.get("sub") or not user.get("email"):
        raise HTTPException(400,"Invalid Google user information")

    if user.get("email_verified") is not True:
        raise HTTPException(403,"Google email is not verified")

    request.session["google_user"]={
        "sub":user["sub"],
        "name":user.get("name") or user["email"],
        "email":user["email"]
    }
    request.session["google_csrf"]=secrets.token_urlsafe(32)
    return RedirectResponse("/auth/google",status_code=303)

@router.post("/logout")
async def logout(request:Request):
    form=await request.form()
    csrf=form.get("csrf")
    expected=request.session.get("google_csrf")
    if not isinstance(csrf,str) or not expected or not secrets.compare_digest(csrf,expected):
        raise HTTPException(403,"Invalid logout request")
    request.session.pop("google_user",None)
    request.session.pop("google_csrf",None)
    return RedirectResponse("/auth/google",status_code=303)

@router.post("/link")
async def link(
    data:GoogleLinkRequest,
    request:Request,
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db)
):
    user=session.user
    validate_account(user)

    if not verify_password(
        data.password.get_secret_value(),
        user.authentication.hashed_pass
    ):
        raise HTTPException(401,"Invalid password")

    validate_mfa(user,data.mfa_code,db)

    if not user.email_verified_at:
        raise HTTPException(403,"Verify your email first")

    state,binder=create_link(
        user.user_id,
        session.session_id,
        user.authentication.credential_version
    )

    try:
        redirect=await oauth.google.authorize_redirect(
            request,
            GOOGLE_LINK_REDIRECT_URI,
            state=state,
            prompt="select_account"
        )
    except httpx.HTTPError:
        raise HTTPException(502,"Unable to connect to Google")

    response=JSONResponse(
        {"authorization_url":redirect.headers["location"]},
        headers={"Cache-Control":"no-store"}
    )

    response.set_cookie(
        key=f"link_{state}",
        value=binder,
        max_age=OAUTH_TRANSACTION_TTL,
        httponly=True,
        secure=True,
        samesite="lax",
        path="/auth/google/link/callback"
    )

    return response


@router.get("/link/callback")
async def link_callback(
    request:Request,
    db:Session=Depends(get_db)
):
    state=request.query_params.get("state")

    if not state:
        raise HTTPException(400,"Missing state")

    binder=request.cookies.get(f"link_{state}")
    tx=consume_link(state,binder)

    try:
        token=await oauth.google.authorize_access_token(request)
    except OAuthError:
        raise HTTPException(400,"Google authentication failed")
    except httpx.HTTPError:
        raise HTTPException(502,"Google token exchange failed")

    claims=token.get("userinfo")

    if not claims:
        raise HTTPException(400,"Invalid Google identity")

    session=db.get(AuthSession,tx["session_id"])

    if not session_valid(session,datetime.now(timezone.utc)):
        raise HTTPException(401,"Session expired or invalid")

    if session.user_id!=tx["user_id"]:
        raise HTTPException(403,"Invalid linking session")

    user=session.user

    if user.authentication.credential_version!=tx["version"]:
        raise HTTPException(403,"Account credentials changed")

    result=link_google_account(user,claims,db)

    response=JSONResponse(
        result,
        headers={"Cache-Control":"no-store"}
    )
    response.delete_cookie(
        key=f"link_{state}",
        path="/auth/google/link/callback",
        secure=True,
        httponly=True,
        samesite="lax"
    )

    return response