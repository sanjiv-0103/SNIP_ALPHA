from datetime import datetime
from typing import Annotated
from pydantic import AnyHttpUrl,BaseModel,EmailStr,Field,field_validator,model_validator
LinkSlug=Annotated[str,Field(min_length=3,max_length=32,pattern=r"^[a-z0-9][a-z0-9_-]{1,30}[a-z0-9]$")]

class LinkCreateRequest(BaseModel):
    destination_url:AnyHttpUrl
    title:str|None=Field(default=None,max_length=140)
    slug:LinkSlug|None=None

    @model_validator(mode="after")
    def normalize_title(self):
        if self.title is not None:
            self.title=self.title.strip() or None
        return self
    
class LinkUpdateRequest(BaseModel):
    destination_url:AnyHttpUrl|None=None
    title:str|None=Field(default=None,max_length=140)
    slug:LinkSlug|None=None
    is_active:bool|None=None

    @model_validator(mode="after")
    def validate_update(self):
        if not self.model_fields_set:
            raise ValueError("Provide at least one field to update")
        if self.title is not None:
            self.title=self.title.strip() or None
        return self

class LinkResponse(BaseModel):
    link_id:int
    title:str|None
    destination_url:str
    slug:str
    short_url:str
    is_active:bool
    is_trashed:bool
    created_by:int
    created_at:datetime
    updated_at:datetime
    click_count:int

class LinkAnalyticsResponse(BaseModel):
    link_id:int
    days:int
    total_clicks:int
    daily_clicks:list[dict[str,int|str]]

class LinkQrResponse(BaseModel):
    filename:str
    image_data_uri:str
    image_url:str|None=None
    object_name:str|None=None
    image_url:str|None=None
    object_name:str|None=None

class LinkShareRequest(BaseModel):
    email:EmailStr
    expires_at:datetime
    @field_validator("email")
    @classmethod
    def normalize_email(cls,value):
        return str(value).lower()
    @field_validator("expires_at")
    @classmethod
    def require_timezone(cls,value):
        if value.tzinfo is None or value.utcoffset() is None:
            raise ValueError("Share expiry must include a timezone")
        return value

class LinkShareResponse(BaseModel):
    share_id:int
    user_id:int
    email:EmailStr
    expires_at:datetime
    created_at:datetime