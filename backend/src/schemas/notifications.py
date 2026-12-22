from datetime import datetime
from pydantic import BaseModel
class ShareNotificationResponse(BaseModel):
    notification_id:int
    link_id:int
    link_title:str|None
    link_slug:str
    link_url:str
    shared_by:str
    created_at:datetime
    expires_at:datetime