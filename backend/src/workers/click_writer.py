import json
import logging
from uuid import UUID
from datetime import datetime
from sqlalchemy.dialects.postgresql import insert
from auth.database import SessionLocal,LinkClick
from auth.tenant_context import set_public_redirect_context
from services.rabbitmq_service import (
    CLICK_QUEUE,
    get_rabbitmq_connection,
    declare_click_queue
)
logger=logging.getLogger(__name__)

def write_click(channel,method,properties,body):
    try:
        event=json.loads(body)
        event_id=str(UUID(event["event_id"]))
        clicked_at=datetime.fromisoformat(event["clicked_at"])
        if clicked_at.utcoffset() is None:
            raise ValueError("Click timestamp must be timezone-aware")
        with SessionLocal() as db:
            set_public_redirect_context(db)
            stmt=insert(LinkClick).values(
                event_id=event_id,
                link_id=event["link_id"],
                clicked_at=clicked_at
            ).on_conflict_do_nothing(
                index_elements=["event_id"]
            )
            db.execute(stmt)
            db.commit()
        channel.basic_ack(delivery_tag=method.delivery_tag)
        logger.info("Processed click event: %s",event_id)
    except Exception:
        logger.exception("Click processing failed")
        raise
def main():
    with get_rabbitmq_connection() as connection:
        channel=connection.channel()
        declare_click_queue(channel)
        channel.basic_qos(prefetch_count=1)
        channel.basic_consume(
            queue=CLICK_QUEUE,
            on_message_callback=write_click,
            auto_ack=False
        )
        logger.info("Click writer started")
        channel.start_consuming()
if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        main()
    except KeyboardInterrupt:
        logger.info("Click writer stopped")