from datetime import datetime
from pydantic import BaseModel,Field

class WorkspaceResponse(BaseModel):
    tenant_id:int
    tenant_name:str
    email_domain:str
    is_active:bool
    created_at:datetime
    member_count:int
    active_member_count:int
    link_count:int
    current_user_role:str

class WorkspaceUpdateRequest(BaseModel):
    tenant_name:str=Field(min_length=2,max_length=100)