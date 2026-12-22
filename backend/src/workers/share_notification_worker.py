import json
import logging
from uuid import UUID
from services.notification_service import deliver_share_email
from services.rabbitmq_service import (
    LINK_SHARE_QUEUE,
    declare_link_share_queue,
    get_rabbitmq_connection,
)
logger=logging.getLogger(__name__)
def write_share_notification(channel,method,properties,body):
    try:
        event=json.loads(body)
        event_id=str(UUID(event["event_id"]))
        tenant_id=int(event["tenant_id"])
        actor_user_id=int(event["actor_user_id"])
        if tenant_id<1 or actor_user_id<1:
            raise ValueError("Tenant and actor IDs must be positive")
    except (KeyError,TypeError,ValueError,json.JSONDecodeError):
        logger.exception("Invalid link-share notification event")
        raise
    try:
        sent=deliver_share_email(tenant_id,event_id,actor_user_id)
    except Exception:
        logger.exception("Link-share notification delivery failed")
        raise
    channel.basic_ack(delivery_tag=method.delivery_tag)
    if sent:
        logger.info("Delivered link-share notification: %s",event_id)
    else:
        logger.info("Skipped duplicate link-share notification: %s",event_id)
def main():
    with get_rabbitmq_connection() as connection:
        channel=connection.channel()
        declare_link_share_queue(channel)
        channel.basic_qos(prefetch_count=1)
        channel.basic_consume(
            queue=LINK_SHARE_QUEUE,
            on_message_callback=write_share_notification,
            auto_ack=False,
        )
        logger.info("Link-share notification worker started")
        channel.start_consuming()
if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    main()