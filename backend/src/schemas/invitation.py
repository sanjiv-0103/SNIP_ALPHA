
from typing import Literal
from pydantic import BaseModel,EmailStr,Field,SecretStr,field_validator
from .register import RegisterRequest

class InviteRequest(BaseModel):
    full_name:str = Field(min_length=2,max_length=100)
    email:EmailStr
    role:Literal["COORDINATOR","MEMBER","VIEWER"]

    @field_validator("full_name",mode="before")
    @classmethod
    def clean_name(cls,value):
        return value.strip() if isinstance(value,str) else value

class InviteResponse(BaseModel):
    message:str
    invitation_token:str
    expires_in_hours:int

class AcceptInviteRequest(BaseModel):
    invitation_token:SecretStr = Field(min_length=1,max_length=128)
    password:SecretStr = Field(min_length=12,max_length=128)

    @field_validator("password")
    @classmethod
    def validate_password(cls,value):
        return RegisterRequest.validate_password(value)

class AcceptInviteResponse(BaseModel):
    message:str
    user_id:int
    tenant_id:int
    role:str
    next_step:str
