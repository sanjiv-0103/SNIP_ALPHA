from pydantic import BaseModel,EmailStr,SecretStr,Field

class MFASetupRequest(BaseModel):
    email:EmailStr
    password:SecretStr

class MFAVerifyRequest(BaseModel):
    email:EmailStr
    password:SecretStr
    code:str = Field(pattern=r"^[0-9]{6}$")