from fastapi import APIRouter
from fastapi.responses import HTMLResponse,RedirectResponse
from auth.google_oidc import get_google_metadata,generate_state,generate_nonce,generate_pkce,build_authorization_url
from auth.session_manager import create_oidc_transaction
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