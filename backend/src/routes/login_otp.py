from fastapi import APIRouter,Depends,Request
from sqlalchemy.orm import Session
from auth.database import get_db
from schemas.login_otp import RequestLoginOTP,VerifyLoginOTP
from services.login_otp_service import request_login_otp,verify_login_otp

router=APIRouter(prefix="/auth",tags=["Email OTP Login"])

@router.post("/request-login-otp")
def request_otp(data:RequestLoginOTP,db:Session=Depends(get_db)):
    return request_login_otp(data,db)

@router.post("/verify-login-otp")
def verify_otp(data:VerifyLoginOTP,request:Request,db:Session=Depends(get_db)):
    ip=request.client.host if request.client else None
    return verify_login_otp(data,db,ip)