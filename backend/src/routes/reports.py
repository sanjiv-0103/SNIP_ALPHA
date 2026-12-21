from fastapi import APIRouter,Depends
from fastapi.responses import RedirectResponse
from sqlalchemy.orm import Session

from auth.database import AuthSession,get_db
from auth.dependencies import get_current_session
from schemas.reports import ReportCreateRequest,ReportResponse
from services.report_service import (
    create_report,
    get_report_download,
    get_report_status,
)


router=APIRouter(prefix="/reports",tags=["Reports"])


@router.post("",response_model=ReportResponse,status_code=202)
def post_report(
    data:ReportCreateRequest=ReportCreateRequest(),
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db),
):
    return create_report(data,session,db)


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


@router.get("/{report_id}/download")
def download_report(
    report_id:int,
    session:AuthSession=Depends(get_current_session),
    db:Session=Depends(get_db),
):
    url=get_report_download(report_id,session,db)
    return RedirectResponse(url=url,status_code=302)
