import logging
import time
from datetime import datetime,time as day_start,timedelta,timezone

from sqlalchemy import and_,func,select

from auth.database import LinkClick,Report,ShortLink,User
from auth.tenant_context import set_report_worker_context,set_tenant_context
from services.report_export_service import render_report
from services.storage_service import MINIO_ERRORS

logger=logging.getLogger(__name__)


def _get_rows(db,tenant_id,start_date,end_date):
    start_at=datetime.combine(
        start_date,
        day_start.min,
        tzinfo=timezone.utc,
    )
    end_before=datetime.combine(
        end_date+timedelta(days=1),
        day_start.min,
        tzinfo=timezone.utc,
    )
    click_range=and_(
        LinkClick.link_id==ShortLink.link_id,
        LinkClick.clicked_at>=start_at,
        LinkClick.clicked_at<end_before,
    )
    return db.execute(select(
        ShortLink.link_id,
        ShortLink.slug,
        ShortLink.title,
        ShortLink.destination_url,
        ShortLink.created_at,
        func.count(LinkClick.click_id).label("click_count"),
    ).outerjoin(
        LinkClick,click_range
    ).where(
        ShortLink.tenant_id==tenant_id,
        ShortLink.deleted_at.is_(None),
    ).group_by(
        ShortLink.link_id,
    ).order_by(
        ShortLink.created_at,
        ShortLink.link_id,
    )).all()


def generate_report(
    session_factory,
    report_id,
    tenant_id=None,
    requested_by=None,
    upload_callback=None,
    set_worker_context=None,
    set_tenant_callback=None,
):
    set_worker_context=set_worker_context or set_report_worker_context
    set_tenant_callback=set_tenant_callback or set_tenant_context
    with session_factory() as db:
        if tenant_id is not None and requested_by is not None:
            set_worker_context(db,tenant_id,requested_by)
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
            raise ValueError("Requester no longer exists")

        set_tenant_callback(db,user)
        report.status="running"
        report.started_at=datetime.now(timezone.utc)
        db.commit()
        time.sleep(0.1)

        rows=_get_rows(
            db,
            report.tenant_id,
            report.start_date,
            report.end_date,
        )
        content=render_report(
            report.format,
            rows,
            report.start_date,
            report.end_date,
        )
        try:
            object_name,_=upload_callback(
                report.report_id,
                report.tenant_id,
                content,
                report.format,
            )
        except MINIO_ERRORS as exc:
            report.status="failed"
            report.error=str(exc)
            db.commit()
            logger.exception("Report generation failed")
            raise

        report.object_name=object_name
        report.status="ready"
        report.ready_at=datetime.now(timezone.utc)
        report.error=None
        db.commit()
