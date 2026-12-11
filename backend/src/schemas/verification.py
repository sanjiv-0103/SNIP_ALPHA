
from pydantic import BaseModel,EmailStr,Field

class VerifyEmailRequest(BaseModel):
    email:EmailStr
    otp:str = Field(pattern=r"^[0-9]{6}$")

class ResendOTPRequest(BaseModel):
    email:EmailStr
