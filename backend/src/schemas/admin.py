from datetime import datetime
from typing import Literal
from pydantic import BaseModel,EmailStr,Field,model_validator
CompanyRole=Literal["ADMIN","COORDINATOR","MEMBER","VIEWER"]

class UserDetails(BaseModel):
    user_id:int|None=None
    invitation_id:int|None=None
    expires_at:datetime|None=None
    name:str
    email:EmailStr
    role:CompanyRole
    status:str
    last_login_at:datetime|None=None
    created_at:datetime

class UserUpdateRequest(BaseModel):
    role:CompanyRole|None=None
    is_active:bool|None=None
    reason:str|None=Field(default=None,max_length=500)

    @model_validator(mode="after")
    def require_update(self):
        if self.role is None and self.is_active is None:
            raise ValueError("Provide a role or account status to update")
        return self

class AdminUserResponse(BaseModel):
    message:str
    user_id:int
    status:str

class AuditLogResponse(BaseModel):
    audit_id:int
    actor_user_id:int|None=None
    action:str
    resource_type:str|None=None
    resource_id:int|None=None
    created_at:datetime

class CompanyResponse(BaseModel):
    tenant_id:int
    tenant_name:str
    email_domain:str
    is_active:bool