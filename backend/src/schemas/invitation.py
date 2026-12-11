from typing import Literal
from pydantic import BaseModel,EmailStr,SecretStr,Field,field_validator
from schemas.register import RegisterRequest

class InviteRequest(BaseModel):
    full_name:str = Field(min_length=2,max_length=100)
    email:EmailStr
    role:Literal["COORDINATOR","MEMBER","VIEWER"]
    expires_in_hours:Literal[24,48,168] = 48
    personal_note:str|None = Field(default=None,max_length=500)

    @field_validator("full_name")
    @classmethod
    def validate_name(cls,value):
        value = value.strip()
        if len(value)<2:
            raise ValueError("Invalid name")
        return value

class InviteResponse(BaseModel):
    message:str
    invitation_id:int
    expires_in_hours:int

class AcceptInviteRequest(BaseModel):
    invitation_token:SecretStr = Field(min_length=1,max_length=128)
    password:SecretStr = Field(min_length=12,max_length=128)
    confirm_password:SecretStr = Field(min_length=12,max_length=128)

    @field_validator("password")
    @classmethod
    def validate_password(cls,value):
        return RegisterRequest.validate_password(value)

class AcceptInviteResponse(BaseModel):
    message:str
    user_id:int
    tenant_id:int
    role:str
    access_token:str
    refresh_token:str
    token_type:str = "bearer"
    expires_in:int
    next_step:str = "HOME"

class ResendInviteRequest(BaseModel):
    invitation_id:int

class RevokeInviteRequest(BaseModel):
    invitation_id:int
    reason:str = Field(min_length=3,max_length=500)