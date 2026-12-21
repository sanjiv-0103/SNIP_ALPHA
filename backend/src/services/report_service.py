import logging
from datetime import datetime,timedelta,timezone
from fastapi import HTTPException
from pika.exceptions import AMQPError
from sqlalchemy import select
from sqlalchemy.exc import IntegrityError
from auth.database import Report
from auth.tenant_context import set_report_worker_context,set_tenant_context
from services.report_generator_service import generate_report as generate_report_file
from services.report_query_service import list_reports as list_report_page
from services.rabbitmq_service import publish_report
from services.storage_service import (
    MINIO_ERRORS,
    get_report_download_url,
    upload_report,
)

logger=logging.getLogger(__name__)
REPORT_DAYS=7

def as_utc(value):
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)

def report_response(report):
    download_url=None
    now=datetime.now(timezone.utc)
    if report.status=="ready" and as_utc(report.expires_at)>now:
        try:
            download_url=get_report_download_url(report.object_name)
        except MINIO_ERRORS as exc:
            logger.warning("Could not create report download link: %s",exc)
    return {
        "report_id":report.report_id,
        "status":report.status,
        "format":report.format,
        "start_date":report.start_date,
        "end_date":report.end_date,
        "download_url":download_url,
        "created_at":report.created_at,
        "started_at":report.started_at,
        "ready_at":report.ready_at,
        "expires_at":report.expires_at,
    }
def report_dates(data):
    today=datetime.now(timezone.utc).date()
    start_date=data.start_date or today-timedelta(days=29)
    end_date=data.end_date or today
    if start_date>end_date:
        raise HTTPException(422,"Choose a start date on or before the end date")
    return start_date,end_date

def new_report(session,report_format,start_date,end_date,idempotency_key):
    return Report(
        tenant_id=session.user.tenant_id,
        requested_by=session.user.user_id,
        status="queued",
        format=report_format,
        start_date=start_date,
        end_date=end_date,
        idempotency_key=idempotency_key,
        expires_at=datetime.now(timezone.utc)+timedelta(days=REPORT_DAYS),
    )
def existing_report(tenant_id,idempotency_key,db):
    if not idempotency_key:
        return None
    return db.scalar(select(Report).where(
        Report.tenant_id==tenant_id,
        Report.idempotency_key==idempotency_key,
    ))
def existing_create_response(report,data):
    if (
        report.format!=data.format
        or (data.start_date and report.start_date!=data.start_date)
        or (data.end_date and report.end_date!=data.end_date)
    ):
        raise HTTPException(
            409,
            "Idempotency key was already used for a different report",
        )
    return report_response(report)

def save_and_queue(report,db,data=None):
    db.add(report)
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        existing=existing_report(
            report.tenant_id,
            report.idempotency_key,
            db,
        )
        if existing:
            if data:
                return existing_create_response(existing,data)
            return existing
        raise

    db.refresh(report)
    try:
        publish_report(report.report_id,report.tenant_id,report.requested_by)
    except (AMQPError,OSError) as exc:
        report.status="failed"
        report.error="Report could not be queued"
        db.commit()
        raise HTTPException(
            503,
            "Report processing is temporarily unavailable",
        ) from exc
    return report


def create_report(data,session,db,idempotency_key=None):
    existing=existing_report(
        session.user.tenant_id,
        idempotency_key,
        db,
    )
    if existing:
        return existing_create_response(existing,data)

    start_date,end_date=report_dates(data)
    report=new_report(
        session,
        data.format,
        start_date,
        end_date,
        idempotency_key,
    )
    report=save_and_queue(report,db,data)
    return report_response(report)

def get_report(report_id,session,db):
    report=db.scalar(select(Report).where(
        Report.report_id==report_id,
        Report.tenant_id==session.user.tenant_id,
    ))
    if not report:
        raise HTTPException(404,"Report not found")
    return report

def list_reports(session,db,limit=10,cursor=None):
    return list_report_page(session,db,limit,cursor)

def get_report_status(report_id,session,db):
    return report_response(get_report(report_id,session,db))


def get_report_download(report_id,session,db):
    report=get_report(report_id,session,db)
    if as_utc(report.expires_at)<=datetime.now(timezone.utc):
        raise HTTPException(410,"Report download has expired")
    if report.status!="ready" or not report.object_name:
        raise HTTPException(409,"Report is not ready")
    try:
        return get_report_download_url(report.object_name)
    except MINIO_ERRORS as exc:
        logger.exception("Report download is unavailable")
        raise HTTPException(
            503,
            "Report download is temporarily unavailable",
        ) from exc


def retry_report(report_id,session,db,idempotency_key):
    existing=existing_report(
        session.user.tenant_id,
        idempotency_key,
        db,
    )
    if existing:
        return report_response(existing)

    source=get_report(report_id,session,db)
    if source.status!="failed":
        raise HTTPException(409,"Only failed reports can be retried")
    report=new_report(
        session,
        source.format,
        source.start_date,
        source.end_date,
        idempotency_key,
    )
    report=save_and_queue(report,db)
    return report_response(report)


def mark_report_failed(report_id,tenant_id,requested_by,error):
    from auth.database import SessionLocal

    with SessionLocal() as db:
        set_report_worker_context(db,tenant_id,requested_by)
        report=db.scalar(select(Report).where(
            Report.report_id==report_id,
            Report.tenant_id==tenant_id,
        ))
        if not report:
            logger.warning(
                "Report %s is no longer available; skipping failed-status update",
                report_id,
            )
            return
        report.status="failed"
        report.error=str(error)
        db.commit()


def generate_report(report_id,tenant_id=None,requested_by=None):
    from auth.database import SessionLocal

    generate_report_file(
        SessionLocal,
        report_id,
        tenant_id,
        requested_by,
        upload_callback=upload_report,
        set_worker_context=set_report_worker_context,
        set_tenant_callback=set_tenant_context,
    )