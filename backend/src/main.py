from routes.password_reset import router as password_reset_router
from fastapi import FastAPI
from routes.register import router as register_router
from routes.login import router as login_router
from routes.session import router as session_router
from routes.invitation import router as invitation_router
from routes.verification import router as verification_router
from routes.mfa import router as mfa_router
from starlette.middleware.sessions import SessionMiddleware
from config.settings import SESSION_SECRET_KEY,OAUTH_SESSION_TTL
from routes.google_auth import router as google_auth_router
from routes.google_oidc import router as google_oidc_router
from routes.login_otp import router as login_otp_router
from routes.classic_session import router as classic_session_router
from routes.admin import router as admin_router
from routes.workspaces import router as workspaces_router
from routes.links import redirect_router,root_redirect_router,router as links_router

app = FastAPI()

app.add_middleware(
    SessionMiddleware,
    secret_key=SESSION_SECRET_KEY,
    session_cookie="snip_oauth_session",
    max_age=OAUTH_SESSION_TTL,
    same_site="lax",
    https_only=True
)

app.include_router(register_router)
app.include_router(login_router)
app.include_router(session_router)
app.include_router(invitation_router)
app.include_router(verification_router)
app.include_router(mfa_router)
app.include_router(password_reset_router)
app.include_router(google_auth_router)
app.include_router(google_oidc_router)
app.include_router(login_otp_router)
app.include_router(classic_session_router)
app.include_router(admin_router)
app.include_router(workspaces_router)
app.include_router(links_router)
app.include_router(redirect_router)
app.include_router(root_redirect_router)

@app.get("/")
def home():
    return {"message":"SNIP_ALPHA Backend Running"}
