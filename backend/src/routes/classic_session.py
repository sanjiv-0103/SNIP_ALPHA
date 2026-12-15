import os
from datetime import datetime,timezone
from fastapi import APIRouter,Depends,Request,Response,HTTPException
from sqlalchemy.orm import Session
from auth.database import get_db
from auth.openapi_responses import ACTIVATION_ERROR_RESPONSES
from schemas.classic_session import ClassicLoginRequest
from schemas.session import UserResponse
from services.classic_session_service import (
    classic_login,get_cookie_session,classic_logout,
    SESSION_HOURS,COOKIE_NAME
)
router=APIRouter(prefix="/auth/session",tags=["Classic Session"])
DEV_MODE=os.getenv("APP_ENV","production")=="development"
ALLOWED_ORIGINS={
    "http://localhost:5173",
    "http://localhost:8000"
} if DEV_MODE else {
    os.getenv("APP_ORIGIN","")
}

def validate_origin(request):
    origin=request.headers.get("origin")
    if not origin or origin not in ALLOWED_ORIGINS:
        raise HTTPException(403,"Invalid request origin")
@router.post("/login",responses=ACTIVATION_ERROR_RESPONSES)
def login(data:ClassicLoginRequest,request:Request,response:Response,db:Session=Depends(get_db)):
    validate_origin(request)

    ip=request.client.host if request.client else None
    token=classic_login(data,db,ip)

    response.set_cookie(
        key=COOKIE_NAME,
        value=token,
        httponly=True,
        secure=not DEV_MODE,
        samesite="lax",
        max_age=SESSION_HOURS*3600,
        path="/auth/session"
    )

    response.headers["Cache-Control"]="no-store"

    return {"message":"Session login successful"}

@router.get("/me",response_model=UserResponse)
def me(request:Request,response:Response,db:Session=Depends(get_db)):
    token=request.cookies.get(COOKIE_NAME)
    session=get_cookie_session(token,db)

    user=session.user

    profile=UserResponse(
        user_id=user.user_id,
        user_name=user.user_name,
        email=user.email,
        tenant_id=user.tenant_id,
        role=user.role.role_name
    )

    session.last_activity_at=datetime.now(timezone.utc)
    db.commit()

    response.headers["Cache-Control"]="no-store"
    return profile

@router.post("/logout")
def logout(request:Request,response:Response,db:Session=Depends(get_db)):
    validate_origin(request)

    token=request.cookies.get(COOKIE_NAME)
    session=get_cookie_session(token,db)

    classic_logout(session,db)

    response.delete_cookie(
        key=COOKIE_NAME,
        path="/auth/session",
        httponly=True,
        secure=not DEV_MODE,
        samesite="lax"
    )

    response.headers["Cache-Control"]="no-store"

    return {"message":"Session logout successful"}