
from pydantic import BaseModel,EmailStr,Field,SecretStr

class UserResponse(BaseModel):
    user_id:int
    user_name:str
    email:EmailStr
    tenant_id:int
    role:str

class RefreshRequest(BaseModel):
    refresh_token:SecretStr = Field(min_length=1,max_length=128)
