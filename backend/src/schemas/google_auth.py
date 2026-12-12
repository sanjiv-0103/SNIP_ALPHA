from pydantic import BaseModel,SecretStr

class GoogleLinkRequest(BaseModel):
    password:SecretStr
    mfa_code:str|None=None

class GoogleLoginRequest(BaseModel):
    mfa_code:str|None=None