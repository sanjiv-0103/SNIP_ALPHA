from typing import Literal
from pydantic import BaseModel,EmailStr,SecretStr,Field,field_validator
from schemas.register import RegisterRequest

class ForgotPasswordRequest(BaseModel):
    email:EmailStr
    reset_type:Literal["OTP","MAGIC_LINK"] = "OTP"

class ResetPasswordRequest(BaseModel):
    email:EmailStr
    reset_type:Literal["OTP","MAGIC_LINK"]
    token:SecretStr = Field(min_length=1,max_length=128)
    new_password:SecretStr = Field(min_length=12,max_length=128)
    confirm_password:SecretStr = Field(min_length=12,max_length=128)

    @field_validator("new_password")
    @classmethod
    def validate_password(cls,value):
        return RegisterRequest.validate_password(value)