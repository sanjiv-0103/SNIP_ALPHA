from datetime import datetime,timedelta,timezone

from sqlalchemy import delete,select
from sqlalchemy.orm import Session

from auth.database import LinkClick,LinkShare,ShortLink
from auth.tenant_context import set_expired_link_cleanup_context

_TRASH_RETENTION_PERIOD=timedelta(days=30)


def cleanup_expired_links(db:Session,now:datetime|None=None)->int:
    if db.in_transaction():
        raise RuntimeError("Link cleanup requires a session with no active transaction")
    current_time=now or datetime.now(timezone.utc)
    if current_time.tzinfo is None or current_time.utcoffset() is None:
        raise ValueError("Cleanup time must be timezone-aware")
    cutoff=current_time-_TRASH_RETENTION_PERIOD

    try:
        with db.begin():
            set_expired_link_cleanup_context(db,cutoff)
            expired_link_ids=list(db.scalars(
                select(ShortLink.link_id).where(
                    ShortLink.deleted_at.is_not(None),
                    ShortLink.deleted_at<=cutoff
                ).with_for_update(skip_locked=True)
            ))
            if not expired_link_ids:
                return 0

            db.execute(delete(LinkShare).where(
                LinkShare.link_id.in_(expired_link_ids)
            ))
            db.execute(delete(LinkClick).where(
                LinkClick.link_id.in_(expired_link_ids)
            ))
            db.execute(delete(ShortLink).where(
                ShortLink.link_id.in_(expired_link_ids),
                ShortLink.deleted_at.is_not(None),
                ShortLink.deleted_at<=cutoff
            ))
        return len(expired_link_ids)
    finally:
        db.info.pop("app_rls_context",None)
