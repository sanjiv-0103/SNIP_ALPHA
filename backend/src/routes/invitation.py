from fastapi import APIRouter,Depends
from sqlalchemy.orm import Session
from auth.database import get_db,AuthSession
from auth.rbac import require_role
from schemas.invitation import (
    InviteRequest,InviteResponse,
    AcceptInviteRequest,AcceptInviteResponse,
    ResendInviteRequest,RevokeInviteRequest
)
from services.invitation_service import (
    create_invitation,accept_invitation,
    resend_invitation,revoke_invitation
)

router = APIRouter(prefix="/auth",tags=["Invitations"])

@router.post("/invite",response_model=InviteResponse,status_code=201)
def invite(
    data:InviteRequest,
    session:AuthSession=Depends(require_role("ADMIN","COORDINATOR")),
    db:Session=Depends(get_db)
):
    return create_invitation(data,session,db)

@router.post("/accept-invite",response_model=AcceptInviteResponse)
def accept_invite(data:AcceptInviteRequest,db:Session=Depends(get_db)):
    return accept_invitation(data,db)

@router.post("/resend-invite",response_model=InviteResponse)
def resend_invite(
    data:ResendInviteRequest,
    session:AuthSession=Depends(require_role("ADMIN","COORDINATOR")),
    db:Session=Depends(get_db)
):
    return resend_invitation(data,session,db)

@router.post("/revoke-invite")
def revoke_invite(
    data:RevokeInviteRequest,
    session:AuthSession=Depends(require_role("ADMIN","COORDINATOR")),
    db:Session=Depends(get_db)
):
    return revoke_invitation(data,session,db)