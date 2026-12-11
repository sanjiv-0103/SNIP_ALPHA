from datetime import datetime,timedelta,timezone
from auth.database import AuthSession,RefreshToken
from auth.security import (
    create_access_token,create_refresh_token,hash_token,
    ACCESS_TOKEN_MINUTES,REFRESH_TOKEN_DAYS
)

def create_session(user,db):
    now = datetime.now(timezone.utc)
    expires = now+timedelta(days=REFRESH_TOKEN_DAYS)

    session = AuthSession(
        user_id=user.user_id,
        last_activity_at=now,
        expires_at=expires
    )
    db.add(session)
    db.flush()

    access = create_access_token(user.user_id,user.tenant_id,session.session_id)
    refresh = create_refresh_token()

    db.add(RefreshToken(
        session_id=session.session_id,
        token_hash=hash_token(refresh),
        expires_at=expires
    ))

    user.last_login_at = now

    return {
        "access_token":access,
        "refresh_token":refresh,
        "token_type":"bearer",
        "expires_in":ACCESS_TOKEN_MINUTES*60
    }