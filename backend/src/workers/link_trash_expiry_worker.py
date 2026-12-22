import json
import logging
from datetime import datetime

from auth.database import SessionLocal
from services.link_cleanup_service import cleanup_expired_link
from services.rabbitmq_service import (
    LINK_TRASH_EXPIRY_QUEUE,
    declare_link_trash_expiry_queues,
    get_rabbitmq_connection,
)

logger=logging.getLogger(__name__)


def expire_trashed_link(channel,method,properties,body):
    try:
        event=json.loads(body)
        tenant_id=int(event["tenant_id"])
        link_id=int(event["link_id"])
        trashed_at=datetime.fromisoformat(event["trashed_at"])
        expires_at=datetime.fromisoformat(event["expires_at"])
        if tenant_id<1 or link_id<1:
            raise ValueError("Tenant and link IDs must be positive")
        if (
            trashed_at.tzinfo is None
            or trashed_at.utcoffset() is None
            or expires_at.tzinfo is None
            or expires_at.utcoffset() is None
        ):
            raise ValueError("Link expiry timestamps must include a timezone")
    except (KeyError,TypeError,ValueError,json.JSONDecodeError):
        logger.exception("Invalid trashed-link expiry event")
        channel.basic_nack(delivery_tag=method.delivery_tag,requeue=False)
        return

    try:
        with SessionLocal() as db:
            deleted=cleanup_expired_link(
                db,
                tenant_id,
                link_id,
                trashed_at,
                expires_at,
            )
    except Exception:
        logger.exception("Could not process trashed-link expiry event")
        channel.basic_nack(delivery_tag=method.delivery_tag,requeue=True)
        return

    channel.basic_ack(delivery_tag=method.delivery_tag)
    if deleted:
        logger.info("Permanently deleted expired link %s",link_id)
    else:
        logger.info("Skipped restored or stale trash event for link %s",link_id)


def main():
    with get_rabbitmq_connection() as connection:
        channel=connection.channel()
        declare_link_trash_expiry_queues(channel)
        channel.basic_qos(prefetch_count=1)
        channel.basic_consume(
            queue=LINK_TRASH_EXPIRY_QUEUE,
            on_message_callback=expire_trashed_link,
            auto_ack=False,
        )
        logger.info("Link trash expiry worker started")
        channel.start_consuming()


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    main()
