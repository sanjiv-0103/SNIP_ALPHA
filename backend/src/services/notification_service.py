from datetime import datetime,timezone
from sqlalchemy import select
from auth.database import SessionLocal,ShareNotification,User
from auth.tenant_context import set_share_worker_context
from services.email_service import render_template,send_email
from services.link_service import public_url
def list_share_notifications(session,db,limit=50):
    rows=db.execute(
        select(ShareNotification,User.user_name)
        .join(
            User,
            (User.tenant_id==ShareNotification.tenant_id)
            & (User.user_id==ShareNotification.shared_by_user_id),
        )
        .where(
            ShareNotification.tenant_id==session.user.tenant_id,
            ShareNotification.recipient_user_id==session.user.user_id,
        )
        .order_by(
            ShareNotification.created_at.desc(),
            ShareNotification.notification_id.desc(),
        )
        .limit(limit)
    ).all()
    return [{
        "notification_id":notification.notification_id,
        "link_id":notification.link_id,
        "link_title":notification.link_title,
        "link_slug":notification.link_slug,
        "link_url":public_url(notification.link_slug),
        "shared_by":shared_by,
        "created_at":notification.created_at,
        "expires_at":notification.expires_at,
    } for notification,shared_by in rows]
def deliver_share_email(tenant_id,event_id,actor_user_id):
    with SessionLocal() as db:
        set_share_worker_context(db,tenant_id,actor_user_id)
        notification=db.scalar(
            select(ShareNotification)
            .where(
                ShareNotification.tenant_id==tenant_id,
                ShareNotification.event_id==event_id,
                ShareNotification.shared_by_user_id==actor_user_id,
            )
            .with_for_update()
        )
        if not notification or notification.email_sent_at is not None:
            return False

        viewer=db.scalar(select(User).where(
            User.tenant_id==tenant_id,
            User.user_id==notification.recipient_user_id,
        ))
        actor=db.scalar(select(User).where(
            User.tenant_id==tenant_id,
            User.user_id==actor_user_id,
        ))
        if not viewer or not actor:
            raise ValueError("Share notification references a missing user")
        short_url=public_url(notification.link_slug)
        subject=f"{actor.user_name} shared a link with you"
        body=(
            f"{actor.user_name} shared {notification.link_title or notification.link_slug} "
            f"with you. Open it: {short_url}\n"
            f"Your access ends at {notification.expires_at.isoformat()}."
        )
        html_body=render_template(
            "link_shared.html",
            actor_name=actor.user_name,
            link_title=notification.link_title or notification.link_slug,
            short_url=short_url,
            expires_at=notification.expires_at.isoformat(),
        )
        send_email(viewer.email,subject,body,html_body)
        notification.email_sent_at=datetime.now(timezone.utc)
        db.commit()
        return True