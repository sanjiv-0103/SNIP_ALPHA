from fastapi import APIRouter,Depends
from sqlalchemy.orm import Session
from auth.database import AuthSession,get_db
from auth.rbac import require_role
from auth.dependencies import get_current_session
from schemas.workspace import WorkspaceResponse,WorkspaceUpdateRequest
from services.workspace_service import rename_workspace,workspace_details
router=APIRouter(prefix="/workspaces",tags=["Workspaces"])

@router.get("/current",response_model=WorkspaceResponse)
def get_current_workspace(
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db)
):
    return workspace_details(session,db)

@router.patch("/current",response_model=WorkspaceResponse)
def update_current_workspace(
    data:WorkspaceUpdateRequest,
    session:AuthSession=Depends(require_role("ADMIN")),
    db:Session=Depends(get_db)
):
    return rename_workspace(data,session,db)