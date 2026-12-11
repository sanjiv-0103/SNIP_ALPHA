from fastapi import APIRouter,Depends,Request
from sqlalchemy.orm import Session
from auth.database import get_db
from schemas.login import LoginRequest,TokenResponse
from services.authentication_service import password_login

router = APIRouter(prefix="/auth",tags=["Authentication"])

@router.post("/login",response_model=TokenResponse)
def login(data:LoginRequest,request:Request,db:Session=Depends(get_db)):
    ip = request.client.host if request.client else None
    return password_login(data,db,ip)