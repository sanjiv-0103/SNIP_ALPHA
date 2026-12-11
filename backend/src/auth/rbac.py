from fastapi import Depends,HTTPException
from sqlalchemy import select
from sqlalchemy.orm import Session
from .database import AuthSession,Role,Permission,RolePermission,get_db
from .dependencies import get_current_session

def require_role(*roles:str):
    def check_role(session:AuthSession=Depends(get_current_session)):
        if session.user.role.role_name not in roles:
            raise HTTPException(status_code=403,detail="Insufficient role privileges")
        return session
    return check_role

def has_permission(session:AuthSession,permission:str,db:Session):
    user = session.user
    stmt = select(Permission.permission_id).join(
        RolePermission,RolePermission.permission_id==Permission.permission_id
    ).join(
        Role,Role.role_id==RolePermission.role_id
    ).where(
        Role.role_id==user.role_id,
        Role.tenant_id==user.tenant_id,
        Permission.permission_name==permission
    )
    return db.scalar(stmt) is not None

def require_permission(permission:str):
    def check_permission(session:AuthSession=Depends(get_current_session),db:Session=Depends(get_db)):
        if not has_permission(session,permission,db):
            raise HTTPException(status_code=403,detail="Insufficient permissions")
        return session
    return check_permission