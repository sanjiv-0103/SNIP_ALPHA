import csv
import io
import logging
import time
from datetime import datetime,timedelta,timezone

from fastapi import HTTPException
from pika.exceptions import AMQPError
from sqlalchemy import func,select

from auth.database import LinkClick,Report,ShortLink
from auth.tenant_context import set_tenant_context
from services.rabbitmq_service import publish_report
from services.storage_service import MINIO_ERRORS,get_report_download_url,upload_report

logger=logging.getLogger(__name__)
REPORT_DAYS=7


def report_response(report):
    download_url=None
    now=datetime.now(timezone.utc)
    expires_at=_as_utc(report.expires_at)
    if report.status=="ready" and expires_at>now:
        try:
            download_url=get_report_download_url(report.object_name)
        except MINIO_ERRORS as exc:
            logger.warning("Could not create report download link: %s",exc)
    return {
        "report_id":report.report_id,
        "status":report.status,
        "format":report.format,
        "download_url":download_url,
        "created_at":report.created_at,
        "started_at":report.started_at,
        "ready_at":report.ready_at,
        "expires_at":report.expires_at,
    }


def _as_utc(value):
    if value.tzinfo is None or value.utcoffset() is None:
        return value.replace(tzinfo=timezone.utc)
    return value.astimezone(timezone.utc)


def create_report(data,session,db):
    now=datetime.now(timezone.utc)
    report=Report(
        tenant_id=session.user.tenant_id,
        requested_by=session.user.user_id,
        status="queued",
        format=data.format,
        expires_at=now+timedelta(days=REPORT_DAYS),
    )
    db.add(report)
    db.commit()
    db.refresh(report)
    try:
        publish_report(report.report_id)
    except (AMQPError,OSError) as exc:
        db.delete(report)
        db.commit()
        raise HTTPException(503,"Report processing is temporarily unavailable") from exc
    return report_response(report)


def get_report(report_id,session,db):
    report=db.scalar(select(Report).where(
        Report.report_id==report_id,
        Report.tenant_id==session.user.tenant_id,
    ))
    if not report:
        raise HTTPException(404,"Report not found")
    return report


def get_report_status(report_id,session,db):
    return report_response(get_report(report_id,session,db))


def get_report_download(report_id,session,db):
    report=get_report(report_id,session,db)
    now=datetime.now(timezone.utc)
    if _as_utc(report.expires_at)<=now:
        raise HTTPException(410,"Report download has expired")
    if report.status!="ready" or not report.object_name:
        raise HTTPException(409,"Report is not ready")
    try:
        return get_report_download_url(report.object_name)
    except MINIO_ERRORS as exc:
        logger.exception("Report download is unavailable")
        raise HTTPException(503,"Report download is temporarily unavailable") from exc


def generate_report(report_id):
    from auth.database import SessionLocal
    from auth.database import User

    with SessionLocal() as db:
        report=db.scalar(select(Report).where(Report.report_id==report_id))
        if not report:
            raise ValueError("Report not found")
        user=db.scalar(select(User).where(
            User.tenant_id==report.tenant_id,
            User.user_id==report.requested_by,
        ))
        if not user:
            report.status="failed"
            report.error="Requester no longer exists"
            db.commit()
            return
        set_tenant_context(db,user)
        report.status="running"
        report.started_at=datetime.now(timezone.utc)
        db.commit()
        time.sleep(0.1)

        rows=db.execute(select(
            ShortLink.link_id,
            ShortLink.slug,
            ShortLink.title,
            ShortLink.destination_url,
            ShortLink.created_at,
            func.count(LinkClick.click_id).label("click_count"),
        ).outerjoin(
            LinkClick,LinkClick.link_id==ShortLink.link_id
        ).where(
            ShortLink.tenant_id==report.tenant_id,
            ShortLink.deleted_at.is_(None),
        ).group_by(
            ShortLink.link_id,
        ).order_by(ShortLink.created_at,ShortLink.link_id)).all()

        output=io.StringIO()
        writer=csv.writer(output)
        writer.writerow(["link_id","slug","title","destination_url","created_at","click_count"])
        for row in rows:
            writer.writerow([
                row.link_id,
                row.slug,
                row.title or "",
                row.destination_url,
                row.created_at.isoformat() if row.created_at else "",
                row.click_count,
            ])

        try:
            object_name,_=upload_report(
                report.report_id,
                report.tenant_id,
                output.getvalue().encode("utf-8"),
            )
        except MINIO_ERRORS as exc:
            report.status="failed"
            report.error=str(exc)
            db.commit()
            logger.exception("Report generation failed")
            return
        now=datetime.now(timezone.utc)
        report.object_name=object_name
        report.status="ready"
        report.ready_at=now
        report.error=None
        db.commit()
