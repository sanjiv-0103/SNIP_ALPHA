from fastapi import APIRouter,Depends,Header,Query
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from auth.database import AuthSession,get_db
from auth.dependencies import get_current_session
from schemas.reports import (
    ReportCreateRequest,
    ReportListResponse,
    ReportResponse,
)
from services.report_service import (
    create_report,
    get_report_download,
    get_report_status,
    list_reports,
    retry_report,
)


router=APIRouter(prefix="/reports",tags=["Reports"])


@router.post("",response_model=ReportResponse,status_code=202)
def post_report(
    data:ReportCreateRequest=ReportCreateRequest(),
    idempotency_key:str|None=Header(
        default=None,
        alias="Idempotency-Key",
        min_length=1,
        max_length=64,
    ),
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db),
):
    return create_report(data,session,db,idempotency_key)


@router.get("",response_model=ReportListResponse)
def get_reports(
    limit:int=Query(default=10,ge=1,le=50),
    cursor:str|None=Query(default=None,max_length=256),
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db),
):
    return list_reports(session,db,limit,cursor)


@router.get("/{report_id}",response_model=ReportResponse)
def get_report(
    report_id:int,
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db),
):
    return get_report_status(report_id,session,db)


@router.get("/{report_id}/status",response_model=ReportResponse)
def get_report_status_alias(
    report_id:int,
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db),
):
    return get_report_status(report_id,session,db)


@router.post("/{report_id}/retry",response_model=ReportResponse,status_code=202)
def retry_failed_report(
    report_id:int,
    idempotency_key:str=Header(
        alias="Idempotency-Key",
        min_length=1,
        max_length=64,
    ),
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db),
):
    return retry_report(report_id,session,db,idempotency_key)


@router.get("/{report_id}/download")
def download_report(
    report_id:int,
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db),
):
    url=get_report_download(report_id,session,db)
    return RedirectResponse(url=url,status_code=302)
