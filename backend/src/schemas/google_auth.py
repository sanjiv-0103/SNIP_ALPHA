from pydantic import BaseModel,SecretStr

class GoogleLinkRequest(BaseModel):
    password:SecretStr