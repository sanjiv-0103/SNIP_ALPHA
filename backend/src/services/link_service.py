import base64
import io
import math
import os
import re
import secrets
import logging
from datetime import datetime,timedelta,timezone
from fastapi import HTTPException
from sqlalchemy import and_,case,func,select
from sqlalchemy.dialects.postgresql import insert as postgresql_insert
from sqlalchemy.dialects.sqlite import insert as sqlite_insert
from sqlalchemy.exc import IntegrityError
from auth.database import Invitation,LinkClick,LinkShare,RateLimit,Role,ShortLink,User
from services.audit_service import create_audit
from auth.tenant_context import set_public_redirect_context
from services.storage_service import MINIO_ERRORS,upload_qr_png

logger=logging.getLogger(__name__)
_REDIRECT_RATE_LIMIT=300
_RATE_LIMIT_WINDOW=timedelta(seconds=60)
_AUTOMATED_USER_AGENT_MARKERS=(
    "bot","crawler","spider","preview","testclient","pytest",
    "playwright","selenium","python-requests","python-httpx",
    "locust","wrk","curl","wget","k6"
)
_SLUG_PATTERN=re.compile(r"^[a-z0-9][a-z0-9_-]{1,30}[a-z0-9]$")
_CREATE_ROLES={"ADMIN","COORDINATOR","MEMBER"}
_MANAGE_ALL_ROLES={"ADMIN","COORDINATOR"}
_RESERVED_SLUGS={
    "account","accept-invite","admin","api","auth","backend-api","forgot-password",
    "links","login","r","reset-password","security","signup",
    "verify-email","verify-login-code","workspaces"
}

def public_url(slug):
    base=os.getenv("PUBLIC_APP_URL") or os.getenv("FRONTEND_URL") or "http://localhost:5173"
    return f"{base.rstrip('/')}/{slug}"
def validate_slug(slug):
    if not _SLUG_PATTERN.fullmatch(slug):
        raise HTTPException(422,"Short code must be 3-32 lowercase letters, numbers, underscores, or hyphens")
    if slug in _RESERVED_SLUGS:
        raise HTTPException(422,"Short code is reserved by the application")
def link_response(link,click_count=0):
    return {
        "link_id":link.link_id,
        "title":link.title,
        "destination_url":link.destination_url,
        "slug":link.slug,
        "short_url":public_url(link.slug),
        "is_active":link.is_active,
        "is_trashed":link.deleted_at is not None,
        "created_by":link.created_by,
        "created_at":link.created_at,
        "updated_at":link.updated_at,
        "click_count":click_count
    }
def get_link(link_id,session,db,lock=False):
    query=select(ShortLink).where(
        ShortLink.link_id==link_id,
        ShortLink.tenant_id==session.user.tenant_id
    )
    if lock:
        query=query.with_for_update()
    link=db.scalar(query)
    if not link:
        raise HTTPException(404,"Link not found")
    if session.user.role.role_name=="VIEWER":
        now=datetime.now(timezone.utc)
        share=db.scalar(select(LinkShare).where(
            LinkShare.tenant_id==session.user.tenant_id,
            LinkShare.link_id==link.link_id,
            LinkShare.user_id==session.user.user_id,
            LinkShare.expires_at>now
        ))
        if not share or not link.is_active or link.deleted_at is not None:
            raise HTTPException(404,"Link not found")
    return link
def require_link_manager(link,actor):
    role=actor.role.role_name
    if role not in _MANAGE_ALL_ROLES and (
        role not in _CREATE_ROLES or link.created_by!=actor.user_id
    ):
        raise HTTPException(403,"Insufficient permissions")
def choose_slug(db,requested=None):
    if requested is not None:
        validate_slug(requested)
        if db.scalar(select(ShortLink.link_id).where(ShortLink.slug==requested)):
            raise HTTPException(409,"Short code already exists")
        return requested
    for _ in range(8):
        slug=secrets.token_hex(4)
        if not db.scalar(select(ShortLink.link_id).where(ShortLink.slug==slug)):
            return slug
    raise HTTPException(503,"Could not allocate a unique short code")
def list_links(session,db,include_trashed=False,search=None):
    role=session.user.role.role_name
    if role=="VIEWER" and include_trashed:
        return []
    query=select(
        ShortLink,
        func.count(LinkClick.click_id).label("click_count")
    ).outerjoin(
        LinkClick,LinkClick.link_id==ShortLink.link_id
    ).where(
        ShortLink.tenant_id==session.user.tenant_id
    )
    if include_trashed:
        query=query.where(ShortLink.deleted_at.is_not(None))
    else:
        query=query.where(ShortLink.deleted_at.is_(None))
    if role=="VIEWER":
        query=query.join(LinkShare,and_(
            LinkShare.tenant_id==ShortLink.tenant_id,
            LinkShare.link_id==ShortLink.link_id,
            LinkShare.user_id==session.user.user_id
        )).where(
            LinkShare.expires_at>datetime.now(timezone.utc),
            ShortLink.is_active.is_(True)
        )
    if search:
        term=f"%{search.strip()}%"
        query=query.where(
            ShortLink.title.ilike(term)
            | ShortLink.slug.ilike(term)
            | ShortLink.destination_url.ilike(term)
        )
    rows=db.execute(query.group_by(ShortLink.link_id).order_by(
        ShortLink.created_at.desc(),
        ShortLink.link_id.desc()
    )).all()
    return [link_response(link,count) for link,count in rows]

def create_link(data,session,db):
    actor=session.user
    if actor.role.role_name not in _CREATE_ROLES:
        raise HTTPException(403,"Insufficient permissions")
    link=ShortLink(
        tenant_id=actor.tenant_id,
        created_by=actor.user_id,
        slug=choose_slug(db,data.slug),
        title=data.title,
        destination_url=str(data.destination_url),
        is_active=True
    )
    db.add(link)
    create_audit(
        db,actor.tenant_id,actor.user_id,
        "SHORT_LINK_CREATED",
        reason=link.slug
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409,"Short code already exists")
    db.refresh(link)
    return link_response(link)

def read_link(link_id,session,db):
    link=get_link(link_id,session,db)
    click_count=db.scalar(select(func.count(LinkClick.click_id)).where(
        LinkClick.link_id==link.link_id
    )) or 0
    return link_response(link,click_count)

def update_link(link_id,data,session,db):
    link=get_link(link_id,session,db,lock=True)
    require_link_manager(link,session.user)
    updates=data.model_dump(exclude_unset=True)
    if "destination_url" in updates and updates["destination_url"] is not None:
        link.destination_url=str(updates["destination_url"])
    if "title" in updates:
        link.title=updates["title"]
    if "slug" in updates and updates["slug"] is not None:
        validate_slug(updates["slug"])
        existing=db.scalar(select(ShortLink.link_id).where(
            ShortLink.slug==updates["slug"],
            ShortLink.link_id!=link.link_id
        ))
        if existing:
            raise HTTPException(409,"Short code already exists")
        link.slug=updates["slug"]
    if "is_active" in updates and updates["is_active"] is not None:
        link.is_active=updates["is_active"]

    create_audit(
        db,session.user.tenant_id,session.user.user_id,
        "SHORT_LINK_UPDATED",
        reason=link.slug
    )
    try:
        db.commit()
    except IntegrityError:
        db.rollback()
        raise HTTPException(409,"Short code already exists")
    db.refresh(link)
    click_count=db.scalar(select(func.count(LinkClick.click_id)).where(
        LinkClick.link_id==link.link_id
    )) or 0
    return link_response(link,click_count)

def set_link_trashed(link_id,trashed,session,db):
    link=get_link(link_id,session,db,lock=True)
    require_link_manager(link,session.user)
    if trashed:
        if link.deleted_at is None:
            link.deleted_at=datetime.now(timezone.utc)
    elif link.deleted_at is not None:
        link.deleted_at=None
    create_audit(
        db,session.user.tenant_id,session.user.user_id,
        "SHORT_LINK_RESTORED" if not trashed else "SHORT_LINK_TRASHED",
        reason=link.slug
    )
    db.commit()
    db.refresh(link)
    click_count=db.scalar(select(func.count(LinkClick.click_id)).where(
        LinkClick.link_id==link.link_id
    )) or 0
    return link_response(link,click_count)

def link_analytics(link_id,days,session,db):
    link=get_link(link_id,session,db)
    now=datetime.now(timezone.utc)
    start=now-timedelta(days=days)
    total=db.scalar(select(func.count(LinkClick.click_id)).where(
        LinkClick.link_id==link.link_id
    )) or 0
    grouped=db.execute(select(
        func.date(LinkClick.clicked_at),
        func.count(LinkClick.click_id)
    ).where(
        LinkClick.link_id==link.link_id,
        LinkClick.clicked_at>=start
    ).group_by(func.date(LinkClick.clicked_at))).all()
    counts={str(day):count for day,count in grouped}
    daily=[]
    for offset in range(days-1,-1,-1):
        day=(now-timedelta(days=offset)).date().isoformat()
        daily.append({"date":day,"clicks":counts.get(day,0)})
    return {
        "link_id":link.link_id,
        "days":days,
        "total_clicks":total,
        "daily_clicks":daily
    }

def link_qr(link_id,session,db):
    link=get_link(link_id,session,db)
    import qrcode
    image=qrcode.make(public_url(link.slug))
    output=io.BytesIO()
    image.save(output,format="PNG")
    png_bytes=output.getvalue()
    encoded=base64.b64encode(png_bytes).decode("ascii")
    filename=f"snip-{link.slug}.png"
    image_url=None
    object_name=None
    try:
        object_name,image_url=upload_qr_png(link.link_id,png_bytes)
    except MINIO_ERRORS as exc:
        logger.warning("QR upload to MinIO failed for link %s: %s",link.link_id,exc)
    return {
        "filename":filename,
        "image_data_uri":f"data:image/png;base64,{encoded}",
        "image_url":image_url,
        "object_name":object_name
    }

def link_shares(link_id,session,db):
    link=get_link(link_id,session,db)
    require_link_manager(link,session.user)
    rows=db.execute(select(LinkShare,User.email).join(
        User,and_(
            User.tenant_id==LinkShare.tenant_id,
            User.user_id==LinkShare.user_id
        )
    ).where(
        LinkShare.tenant_id==session.user.tenant_id,
        LinkShare.link_id==link.link_id
    ).order_by(LinkShare.expires_at)).all()
    return [{
        "share_id":share.share_id,
        "user_id":share.user_id,
        "email":email,
        "expires_at":share.expires_at,
        "created_at":share.created_at
    } for share,email in rows]

def create_link_share(link_id,data,session,db):
    link=get_link(link_id,session,db,lock=True)
    require_link_manager(link,session.user)
    now=datetime.now(timezone.utc)
    expires_at=data.expires_at
    if expires_at.tzinfo is None or expires_at.utcoffset() is None or expires_at<=now:
        raise HTTPException(422,"Share expiry must be in the future")
    email=str(data.email).lower()
    user=db.scalar(select(User).where(
        User.tenant_id==session.user.tenant_id,
        User.email==email
    ))
    if not user:
        pending=db.scalar(select(Invitation).join(
            Role,and_(
                Role.tenant_id==Invitation.tenant_id,
                Role.role_id==Invitation.role_id
            )
        ).where(
            Invitation.tenant_id==session.user.tenant_id,
            Invitation.email==email,
            Invitation.accepted_at.is_(None),
            Invitation.revoked_at.is_(None),
            Invitation.expires_at>now,
            Role.role_name=="VIEWER"
        ))
        if pending:
            raise HTTPException(422,"Viewer must accept the workspace invitation before link sharing")
        raise HTTPException(422,"Link sharing requires an accepted Viewer account")
    if not user.is_active or user.role.role_name!="VIEWER":
        raise HTTPException(422,"Link shares can only be granted to active Viewer accounts")

    share=db.scalar(select(LinkShare).where(
        LinkShare.tenant_id==session.user.tenant_id,
        LinkShare.link_id==link.link_id,
        LinkShare.user_id==user.user_id
    ).with_for_update())
    if share:
        share.expires_at=expires_at
    else:
        share=LinkShare(
            tenant_id=session.user.tenant_id,
            link_id=link.link_id,
            user_id=user.user_id,
            created_by=session.user.user_id,
            expires_at=expires_at
        )
        db.add(share)
    create_audit(
        db,session.user.tenant_id,session.user.user_id,
        "SHORT_LINK_SHARED",
        reason=f"{link.slug}:{user.user_id}"
    )
    db.commit()
    db.refresh(share)
    return {
        "share_id":share.share_id,
        "user_id":share.user_id,
        "email":user.email,
        "expires_at":share.expires_at,
        "created_at":share.created_at
    }

def delete_link_share(link_id,share_id,session,db):
    link=get_link(link_id,session,db,lock=True)
    require_link_manager(link,session.user)
    share=db.scalar(select(LinkShare).where(
        LinkShare.tenant_id==session.user.tenant_id,
        LinkShare.link_id==link.link_id,
        LinkShare.share_id==share_id
    ).with_for_update())
    if not share:
        raise HTTPException(404,"Link share not found")
    create_audit(
        db,session.user.tenant_id,session.user.user_id,
        "SHORT_LINK_SHARE_REVOKED",
        reason=f"{link.slug}:{share.user_id}"
    )
    db.delete(share)
    db.commit()
    return {"message":"Link share revoked"}

def _increment_redirect_rate_limit(db,ip_address,now):
    dialect=db.get_bind().dialect.name
    insert_statement={
        "postgresql":postgresql_insert,
        "sqlite":sqlite_insert
    }.get(dialect)
    if insert_statement is None:
        raise RuntimeError(f"Redirect rate limiting is unsupported for database dialect: {dialect}")

    expired=RateLimit.window_started_at<=now-_RATE_LIMIT_WINDOW
    statement=insert_statement(RateLimit).values(
        ip_address=ip_address,
        window_started_at=now,
        request_count=1
    ).on_conflict_do_update(
        index_elements=[RateLimit.ip_address],
        set_={
            "window_started_at":case(
                (expired,now),
                else_=RateLimit.window_started_at
            ),
            "request_count":case(
                (expired,1),
                (RateLimit.request_count<_REDIRECT_RATE_LIMIT+1,RateLimit.request_count+1),
                else_=RateLimit.request_count
            )
        }
    ).returning(RateLimit.request_count,RateLimit.window_started_at)
    return db.execute(statement).one()

def _is_automated_redirect(user_agent):
    normalized=(user_agent or "").lower()
    return any(marker in normalized for marker in _AUTOMATED_USER_AGENT_MARKERS)

def resolve_short_link(slug,db,client_ip=None,user_agent=None):
    set_public_redirect_context(db)
    link=db.scalar(select(ShortLink).where(
        ShortLink.slug==slug,
        ShortLink.is_active.is_(True),
        ShortLink.deleted_at.is_(None)
    ))
    if not link:
        raise HTTPException(404,"Link not found")
    now=datetime.now(timezone.utc)
    request_count,window_started_at=_increment_redirect_rate_limit(
        db,client_ip or "unknown",now
    )
    if request_count>_REDIRECT_RATE_LIMIT:
        db.commit()
        if window_started_at.tzinfo is None:
            window_started_at=window_started_at.replace(tzinfo=timezone.utc)
        retry_after=max(
            1,
            math.ceil(
                (window_started_at+_RATE_LIMIT_WINDOW-now).total_seconds()
            )
        )
        raise HTTPException(
            429,
            "Redirect rate limit exceeded",
            headers={"Retry-After":str(retry_after)}
        )
    if not _is_automated_redirect(user_agent):
        db.add(LinkClick(link_id=link.link_id,clicked_at=now))
    db.commit()
    return link.destination_url