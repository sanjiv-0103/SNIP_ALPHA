from datetime import date,datetime
from typing import Literal

from pydantic import BaseModel,model_validator


class ReportCreateRequest(BaseModel):
    format:Literal["csv","pdf"]="csv"
    start_date:date|None=None
    end_date:date|None=None

    @model_validator(mode="after")
    def validate_date_range(self):
        if self.start_date and self.end_date and self.start_date>self.end_date:
            raise ValueError("start_date must be on or before end_date")
        return self


class ReportResponse(BaseModel):
    report_id:int
    status:str
    format:str
    start_date:date
    end_date:date
    download_url:str|None=None
    created_at:datetime
    started_at:datetime|None=None
    ready_at:datetime|None=None
    expires_at:datetime


class ReportListItem(BaseModel):
    report_id:int
    status:str
    format:str
    start_date:date
    end_date:date
    created_at:datetime
    started_at:datetime|None=None
    ready_at:datetime|None=None
    expires_at:datetime


class ReportListResponse(BaseModel):
    items:list[ReportListItem]
    next_cursor:str|None=None
