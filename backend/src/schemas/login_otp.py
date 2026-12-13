from pydantic import BaseModel,EmailStr,Field
class RequestLoginOTP(BaseModel):
    email:EmailStr
class VerifyLoginOTP(BaseModel):
    email:EmailStr
    otp:str=Field(pattern=r"^[0-9]{6}$")
    mfa_code:str|None=None