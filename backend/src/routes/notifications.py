from fastapi import APIRouter,Depends,Query
from sqlalchemy.orm import Session
from auth.database import AuthSession,get_db
from auth.dependencies import get_current_session
from schemas.notifications import ShareNotificationResponse
from services.notification_service import list_share_notifications
router=APIRouter(prefix="/notifications",tags=["Notifications"])
@router.get("",response_model=list[ShareNotificationResponse])
def get_notifications(
    limit:int=Query(default=50,ge=1,le=100),
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db),
):
    return list_share_notifications(session,db,limit)