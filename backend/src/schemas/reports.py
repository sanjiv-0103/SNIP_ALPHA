from datetime import datetime
from typing import Literal
from pydantic import BaseModel


class ReportCreateRequest(BaseModel):
    format:Literal["csv"]="csv"


class ReportResponse(BaseModel):
    report_id:int
    status:str
    format:str
    download_url:str|None=None
    created_at:datetime
    started_at:datetime|None=None
    ready_at:datetime|None=None
    expires_at:datetime
