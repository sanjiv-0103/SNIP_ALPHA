import base64
import binascii

from fastapi import HTTPException
from sqlalchemy import select

from auth.database import Report

DEFAULT_PAGE_SIZE=10
MAX_PAGE_SIZE=50


def encode_cursor(report):
    return base64.urlsafe_b64encode(
        str(report.report_id).encode()
    ).decode().rstrip("=")


def decode_cursor(cursor):
    try:
        padded=cursor+"="*((4-len(cursor)%4)%4)
        value=base64.b64decode(
            padded.encode(),
            altchars=b"-_",
            validate=True,
        ).decode()
        report_id=int(value)
        if report_id<1:
            raise ValueError("Report ID must be positive")
        return report_id
    except (binascii.Error,UnicodeDecodeError,ValueError) as exc:
        raise HTTPException(422,"Invalid report pagination cursor") from exc


def list_reports(session,db,limit=DEFAULT_PAGE_SIZE,cursor=None):
    limit=min(max(limit,1),MAX_PAGE_SIZE)
    query=select(Report).where(
        Report.tenant_id==session.user.tenant_id,
    )
    if cursor:
        query=query.where(Report.report_id<decode_cursor(cursor))
    reports=db.scalars(
        query.order_by(Report.report_id.desc()).limit(limit+1)
    ).all()
    has_more=len(reports)>limit
    items=reports[:limit]
    return {
        "items":[{
            "report_id":report.report_id,
            "status":report.status,
            "format":report.format,
            "start_date":report.start_date,
            "end_date":report.end_date,
            "created_at":report.created_at,
            "started_at":report.started_at,
            "ready_at":report.ready_at,
            "expires_at":report.expires_at,
        } for report in items],
        "next_cursor":encode_cursor(items[-1])
        if has_more and items else None,
    }
