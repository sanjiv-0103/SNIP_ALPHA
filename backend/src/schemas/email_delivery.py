from datetime import datetime
from pydantic import BaseModel
class EmailLogResponse(BaseModel):
    email_log_id:int
    invitation_id:int|None
    recipient_email:str
    subject:str
    status:str
    priority:int
    attempt_count:int
    total_attempts:int
    retry_generation:int
    last_error:str|None
    last_attempt_at:datetime|None
    next_attempt_at:datetime|None
    sent_at:datetime|None
    created_at:datetime