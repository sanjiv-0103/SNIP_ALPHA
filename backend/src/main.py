from routes.password_reset import router as password_reset_router
from fastapi import FastAPI
from routes.register import router as register_router
from routes.login import router as login_router
from routes.session import router as session_router
from routes.invitation import router as invitation_router
from routes.verification import router as verification_router
from routes.mfa import router as mfa_router

app = FastAPI()

app.include_router(register_router)
app.include_router(login_router)
app.include_router(session_router)
app.include_router(invitation_router)
app.include_router(verification_router)
app.include_router(mfa_router)
app.include_router(password_reset_router)

@app.get("/")
def home():
    return {"message":"SNIP_ALPHA Backend Running"}
