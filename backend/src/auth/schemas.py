from pydantic import BaseModel,EmailStr,Field,field_validator,SecretStr,StrictBool
from typing import Literal

PERSONAL_DOMAINS = {
    "gmail.com","yahoo.com","outlook.com","hotmail.com",
    "icloud.com","aol.com","live.com","proton.me","protonmail.com"
}

class RegisterRequest(BaseModel):
    full_name:str = Field(min_length=2,max_length=100)
    email:EmailStr
    tenant_name:str = Field(min_length=2,max_length=100)
    password:SecretStr = Field(min_length=12,max_length=128)
    accept_terms:StrictBool

    @field_validator("full_name","tenant_name",mode="before")
    @classmethod
    def clean_name(cls,value):
        return value.strip() if isinstance(value,str) else value

    @field_validator("email")
    @classmethod
    def validate_email(cls,value):
        email = value.lower()
        domain = email.rsplit("@",1)[1]
        if domain in PERSONAL_DOMAINS:
            raise ValueError("Use your company email address")
        return email

    @field_validator("password")
    @classmethod
    def validate_password(cls,value):
        pwd = value.get_secret_value()
        if not any(c.isupper() for c in pwd):
            raise ValueError("Password must contain an Uppercase letter")
        if not any(c.islower() for c in pwd):
            raise ValueError("Password must contain a lowerCase letter")
        if not any(c.isdigit() for c in pwd):
            raise ValueError("Password must contain a number")
        if not any(not c.isalnum() and not c.isspace() for c in pwd):
            raise ValueError("Password must contain a SPEcial character")
        return value

    @field_validator("accept_terms")
    @classmethod
    def validate_terms(cls,value):
        if not value:
            raise ValueError("Terms and conditions must be accepted")
        return value

class RegisterResponse(BaseModel):
    message:str
    tenant_id:int
    user_id:int
    tenant_name:str
    email:EmailStr
    email_domain:str
    role:str
    is_active:bool
    next_step:str

class LoginRequest(BaseModel):
    email:EmailStr
    password:SecretStr = Field(min_length=1,max_length=128)

class TokenResponse(BaseModel):
    access_token:str
    refresh_token:str
    token_type:str="bearer"
    expires_in:int

class UserResponse(BaseModel):
    user_id:int
    user_name:str
    email:EmailStr
    tenant_id:int
    role:str

class RefreshRequest(BaseModel):
    refresh_token:SecretStr = Field(min_length=1,max_length=128)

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