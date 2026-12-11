
from datetime import datetime,timedelta,timezone
from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from auth.database import get_db,Tenant,User,AuthSession,RefreshToken
from auth.security import verify_password,create_access_token,create_refresh_token,hash_token,DUMMY_HASH,ACCESS_TOKEN_MINUTES,REFRESH_TOKEN_DAYS
from schemas.login import LoginRequest,TokenResponse

router = APIRouter(prefix="/auth",tags=["Authentication"])

@router.post("/login",response_model=TokenResponse)
def login(data:LoginRequest,db:Session=Depends(get_db)):
    email=str(data.email).lower()
    domain=email.rsplit("@",1)[1]
    tenant=db.scalar(select(Tenant).where(Tenant.email_domain==domain))
    user=None

    if tenant:
        user=db.scalar(select(User).where(
            User.email==email,User.tenant_id==tenant.tenant_id
        ))
    auth=user.authentication if user else None
    hashed=auth.hashed_pass if auth else DUMMY_HASH
    valid=verify_password(data.password.get_secret_value(),hashed)

    if not auth or not valid:
        raise HTTPException(status_code=401,detail="Invalid email or password")
    if not tenant.is_active or not user.is_active:
        raise HTTPException(status_code=403,detail="Account is inactive")
    if auth.must_change_password or auth.is_temporary_password:
        raise HTTPException(status_code=403,detail="Password change required")
    now = datetime.now(timezone.utc)
    expires = now+timedelta(days=REFRESH_TOKEN_DAYS)
    try:
        session = AuthSession(user_id=user.user_id,last_activity_at=now,expires_at=expires)
        db.add(session)
        db.flush()
        access = create_access_token(user.user_id,tenant.tenant_id,session.session_id)
        refresh = create_refresh_token()
        token = RefreshToken(session_id=session.session_id,token_hash=hash_token(refresh),expires_at=expires)
        db.add(token)
        user.last_login_at = now
        db.commit()

        return TokenResponse(access_token=access,refresh_token=refresh,expires_in=ACCESS_TOKEN_MINUTES*60)
    except Exception:
        db.rollback()
        raise