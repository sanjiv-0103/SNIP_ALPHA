from fastapi import APIRouter,Depends
from sqlalchemy.orm import Session
from auth.database import get_db
from schemas.password_reset import ForgotPasswordRequest,ResetPasswordRequest
from services.password_reset_service import request_reset,reset_password

router = APIRouter(prefix="/auth",tags=["Password Recovery"])

@router.post("/forgot-password")
def forgot_password(data:ForgotPasswordRequest,db:Session=Depends(get_db)):
    return request_reset(data,db)

@router.post("/reset-password")
def reset(data:ResetPasswordRequest,db:Session=Depends(get_db)):
    return reset_password(data,db)