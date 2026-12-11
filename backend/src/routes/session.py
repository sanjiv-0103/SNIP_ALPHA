
from datetime import datetime,timezone
from fastapi import APIRouter,Depends,HTTPException
from sqlalchemy import select,update
from sqlalchemy.orm import Session
from auth.database import get_db,AuthSession,RefreshToken
from auth.dependencies import get_current_session,session_valid
from auth.security import create_access_token,create_refresh_token,hash_token,ACCESS_TOKEN_MINUTES
from schemas.login import TokenResponse
from schemas.session import UserResponse,RefreshRequest

router = APIRouter(prefix="/auth",tags=["Authentication"])

@router.get("/me",response_model=UserResponse)
def me(session:AuthSession=Depends(get_current_session)):
    user = session.user
    return UserResponse(
        user_id=user.user_id,
        user_name=user.user_name,
        email=user.email,
        tenant_id=user.tenant_id,
        role=user.role.role_name
    )

@router.post("/refresh",response_model=TokenResponse)
def refresh(data:RefreshRequest,db:Session=Depends(get_db)):
    hashed = hash_token(data.refresh_token.get_secret_value())
    error = HTTPException(status_code=401,detail="Invalid or expired refresh token")
    session_id = db.scalar(select(RefreshToken.session_id).where(
        RefreshToken.token_hash==hashed
    ))
    if session_id is None:
        raise error
    session = db.scalar(select(AuthSession).where(
        AuthSession.session_id==session_id
    ).with_for_update())
    token = db.scalar(select(RefreshToken).where(
        RefreshToken.token_hash==hashed
    ).with_for_update())
    now = datetime.now(timezone.utc)
    if not token or token.revoked_at is not None or token.expires_at<=now:
        raise error
    if not session_valid(session,now):
        raise error
    try:
        user = session.user
        access = create_access_token(user.user_id,user.tenant_id,session.session_id)
        new_refresh = create_refresh_token()
        token.revoked_at = now
        session.last_activity_at = now

        db.add(RefreshToken(session_id=session.session_id,token_hash=hash_token(new_refresh),expires_at=session.expires_at))
        db.commit()
        return TokenResponse(access_token=access,refresh_token=new_refresh,expires_in=ACCESS_TOKEN_MINUTES*60)

    except Exception:
        db.rollback()
        raise

@router.post("/logout")
def logout(session:AuthSession=Depends(get_current_session),db:Session=Depends(get_db)):
    try:
        session = db.scalar(select(AuthSession).where(AuthSession.session_id==session.session_id).with_for_update().execution_options(populate_existing=True))
        now = datetime.now(timezone.utc)
        if session.revoked_at is None:
            session.revoked_at = now
        db.execute(update(RefreshToken).where(
            RefreshToken.session_id==session.session_id,
            RefreshToken.revoked_at.is_(None)
        ).values(revoked_at=now))
        db.commit()
        return {"message":"Logout successful"}
    except Exception:
        db.rollback()
        raise