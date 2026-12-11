from fastapi import FastAPI
from routes.register import router as register_router
from routes.login import router as login_router
from routes.session import router as session_router
from routes.invitation import router as invitation_router

app = FastAPI()

app.include_router(register_router)
app.include_router(login_router)
app.include_router(session_router)
app.include_router(invitation_router)

@app.get("/")
def home():
    return {"message":"API is running successfully"}