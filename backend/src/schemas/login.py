from pydantic import BaseModel,EmailStr,SecretStr,Field
class LoginRequest(BaseModel):
    email:EmailStr
    password:SecretStr = Field(min_length=1,max_length=128)
    mfa_code:str|None = Field(default=None,pattern=r"^[0-9]{6}$")

class TokenResponse(BaseModel):
    access_token:str
    refresh_token:str
    token_type:str = "bearer"
    expires_in:int