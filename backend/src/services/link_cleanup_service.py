from datetime import datetime,timedelta,timezone

from sqlalchemy import delete,select
from sqlalchemy.orm import Session

from auth.database import LinkClick,LinkShare,ShortLink
from auth.tenant_context import set_expired_link_cleanup_context
from config.link_retention import LINK_TRASH_RETENTION_SECONDS

_TRASH_RETENTION_PERIOD=timedelta(seconds=LINK_TRASH_RETENTION_SECONDS)


def _require_aware(value:datetime)->datetime:
    if value.tzinfo is None or value.utcoffset() is None:
        raise ValueError("Cleanup timestamps must be timezone-aware")
    return value.astimezone(timezone.utc)


def _delete_link_records(
    db:Session,
    link_ids:list[int],
    deleted_before:datetime,
)->None:
    db.execute(delete(LinkShare).where(LinkShare.link_id.in_(link_ids)))
    db.execute(delete(LinkClick).where(LinkClick.link_id.in_(link_ids)))
    db.execute(delete(ShortLink).where(
        ShortLink.link_id.in_(link_ids),
        ShortLink.deleted_at.is_not(None),
        ShortLink.deleted_at<=deleted_before,
    ))


def cleanup_expired_links(db:Session,now:datetime|None=None)->int:
    if db.in_transaction():
        raise RuntimeError("Link cleanup requires a session with no active transaction")
    current_time=_require_aware(now or datetime.now(timezone.utc))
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

            _delete_link_records(db,expired_link_ids,cutoff)
        return len(expired_link_ids)
    finally:
        db.info.pop("app_rls_context",None)


def cleanup_expired_link(
    db:Session,
    tenant_id:int,
    link_id:int,
    trashed_at:datetime,
    expires_at:datetime,
    now:datetime|None=None,
)->bool:
    if db.in_transaction():
        raise RuntimeError("Link cleanup requires a session with no active transaction")
    trashed_at=_require_aware(trashed_at)
    expires_at=_require_aware(expires_at)
    current_time=_require_aware(now or datetime.now(timezone.utc))
    if expires_at<=trashed_at:
        raise ValueError("Link expiry must follow its trash timestamp")
    if current_time<expires_at:
        return False

    try:
        with db.begin():
            set_expired_link_cleanup_context(db,expires_at)
            expired_link_id=db.scalar(
                select(ShortLink.link_id).where(
                    ShortLink.tenant_id==tenant_id,
                    ShortLink.link_id==link_id,
                    ShortLink.deleted_at==trashed_at,
                    ShortLink.deleted_at.is_not(None),
                    ShortLink.deleted_at<=expires_at,
                ).with_for_update(skip_locked=True)
            )
            if expired_link_id is None:
                return False
            _delete_link_records(db,[expired_link_id],expires_at)
        return True
    finally:
        db.info.pop("app_rls_context",None)
