from fastapi import APIRouter,Depends,Query
from sqlalchemy.orm import Session
from auth.database import get_db,AuthSession
from auth.rbac import require_role
from services.admin_service import list_users,send_reset_link,update_user
from schemas.admin import AdminUserResponse,UserDetails,UserUpdateRequest
from schemas.invitation import InviteRequest,InviteResponse
from services.invitation_service import create_invitation
from services.email_delivery_service import list_email_logs,retry_email_log
from schemas.email_delivery import EmailLogResponse
router=APIRouter(prefix="/admin",tags=["Admin Management"])

@router.get("/test")
def admin_test(session:AuthSession=Depends(require_role("ADMIN"))):
    return {"message":"Admin router working"}

@router.get("/users", response_model=list[UserDetails])
def get_users(
    session:AuthSession=Depends(require_role("ADMIN")),
    db:Session=Depends(get_db)
):
    return list_users(session,db)

@router.post("/users",response_model=InviteResponse,status_code=201)
def invite_user(
    data:InviteRequest,
    session:AuthSession=Depends(require_role("ADMIN")),
    db:Session=Depends(get_db)
):
    return create_invitation(data,session,db)

@router.post("/users/{user_id}/reset-password")
def reset_user_password(
    user_id:int,
    session:AuthSession=Depends(require_role("ADMIN")),
    db:Session=Depends(get_db)
):
    return send_reset_link(user_id,session,db)

@router.patch("/users/{user_id}",response_model=AdminUserResponse)
def patch_user(
    user_id:int,
    data:UserUpdateRequest,
    session:AuthSession=Depends(require_role("ADMIN")),
    db:Session=Depends(get_db)
):
    return update_user(user_id,data,session,db)

@router.get("/email-logs",response_model=list[EmailLogResponse])
def get_email_logs(
    limit:int=Query(default=50,ge=1,le=100),
    session:AuthSession=Depends(require_role("ADMIN")),
    db:Session=Depends(get_db)
):
    return list_email_logs(session,db,limit)

@router.post("/email-logs/{email_log_id}/retry")
def retry_failed_email(
    email_log_id:int,
    session:AuthSession=Depends(require_role("ADMIN")),
    db:Session=Depends(get_db)
):
    return retry_email_log(email_log_id,session,db)