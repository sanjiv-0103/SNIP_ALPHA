from pydantic import BaseModel,EmailStr,SecretStr
class ClassicLoginRequest(BaseModel):
    email:EmailStr
    password:SecretStr
    mfa_code:str|None=None