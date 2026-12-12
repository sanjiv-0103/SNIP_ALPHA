import re
from fastapi import APIRouter,Request,HTTPException
from fastapi.responses import HTMLResponse,RedirectResponse,JSONResponse
from auth.google_oidc import get_google_metadata,generate_state,generate_nonce,generate_pkce,build_authorization_url,exchange_code
from auth.session_manager import create_oidc_transaction,consume_oidc_transaction
from config.settings import GOOGLE_OIDC_REDIRECT_URI,OAUTH_TRANSACTION_TTL

router=APIRouter(
    prefix="/auth/oidc",
    tags=["Manual Google OIDC"]
)

@router.get("",response_class=HTMLResponse)
def home():
    return """
    <html>
        <head>
            <title>SNIP_ALPHA Manual OIDC</title>
        </head>
        <body>
            <h1>SNIP_ALPHA</h1>
            <h2>Manual Google OIDC Authentication</h2>
            <a href="/auth/oidc/login">Sign in with Google</a>
        </body>
    </html>
    """

@router.get("/login")
async def login():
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
    response=RedirectResponse(
        url=url,
        status_code=302,
        headers={"Cache-Control":"no-store"}
    )
    response.set_cookie(
        key=f"oidc_{state}",
        value=binder,
        max_age=OAUTH_TRANSACTION_TTL,
        httponly=True,
        secure=True,
        samesite="lax",
        path="/auth/oidc/callback"
    )
    return response

@router.get("/callback")
async def callback(request:Request):
    state=request.query_params.get("state")

    if not state or not re.fullmatch(r"[A-Za-z0-9_-]{43}",state):
        raise HTTPException(
            400,
            "Invalid or missing state",
            headers={"Cache-Control":"no-store"}
        )
    cookie_name=f"oidc_{state}"
    binder=request.cookies.get(cookie_name)

    if not binder:
        raise HTTPException(
            400,
            "Missing OIDC browser session",
            headers={"Cache-Control":"no-store"}
        )
    tx=consume_oidc_transaction(state,binder)

    try:
        if request.query_params.get("error"):
            raise HTTPException(400,"Google authorization denied")

        code=request.query_params.get("code")

        if not code:
            raise HTTPException(400,"Authorization code missing")

        metadata=await get_google_metadata()
        tokens=await exchange_code(
            metadata,
            code,
            tx["code_verifier"],
            tx["redirect_uri"]
        )
        response=JSONResponse(
            {
                "message":"Authorization code exchanged successfully",
                "access_token_received":bool(tokens.get("access_token")),
                "id_token_received":bool(tokens.get("id_token")),
                "refresh_token_received":bool(tokens.get("refresh_token")),
                "identity_validated":False,
                "next_step":"ID token and UserInfo validation"
            },
            headers={"Cache-Control":"no-store"}
        )
    except HTTPException as exc:
        response=JSONResponse(
            {"detail":exc.detail},
            status_code=exc.status_code,
            headers={"Cache-Control":"no-store"}
        )
    response.delete_cookie(
        key=cookie_name,
        path="/auth/oidc/callback",
        secure=True,
        httponly=True,
        samesite="lax"
    )
    return response