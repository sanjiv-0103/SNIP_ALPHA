import json
import logging
import pika
from services.email_service import send_email
from services.email_delivery_service import (
    MAX_EMAIL_ATTEMPTS,
    process_email_attempt,
    validate_email_payload_encryption,
)
from services.rabbitmq_service import (
    EMAIL_DLQ,
    EMAIL_QUEUE,
    declare_email_queues,
    get_rabbitmq_connection,
)
logger=logging.getLogger(__name__)
def _dead_letter_invalid(channel,method,properties,body):
    channel.basic_publish(
        exchange="",
        routing_key=EMAIL_DLQ,
        body=body,
        properties=pika.BasicProperties(
            delivery_mode=2,
            content_type="application/json",
            message_id=getattr(properties,"message_id",None),
            priority=min(max(int(getattr(properties,"priority",0) or 0),0),10),
        ),
        mandatory=True,
    )
    channel.basic_ack(delivery_tag=method.delivery_tag)
def write_email(channel,method,properties,body):
    try:
        event=json.loads(body)
        event={
            "email_log_id":int(event["email_log_id"]),
            "tenant_id":int(event["tenant_id"]),
            "actor_user_id":int(event["actor_user_id"]),
            "attempt":int(event["attempt"]),
            "generation":int(event["generation"]),
        }
        if (
            min(event.values())<0
            or event["email_log_id"]<1
            or event["tenant_id"]<1
            or event["actor_user_id"]<1
            or not 1<=event["attempt"]<=MAX_EMAIL_ATTEMPTS
        ):
            raise ValueError("Invalid email delivery event")
    except (KeyError,TypeError,ValueError,json.JSONDecodeError):
        logger.exception("Invalid email delivery message")
        try:
            _dead_letter_invalid(channel,method,properties,body)
        except Exception:
            logger.exception("Could not dead-letter invalid email message")
            channel.basic_nack(delivery_tag=method.delivery_tag,requeue=True)
        return

    try:
        result=process_email_attempt(event,send_email)
    except Exception:
        logger.exception("Email delivery processing failed")
        channel.basic_nack(delivery_tag=method.delivery_tag,requeue=True)
        return
    channel.basic_ack(delivery_tag=method.delivery_tag)
    logger.info(
        "Email log %s attempt %s: %s",
        event["email_log_id"],
        event["attempt"],
        result,
    )
def main():
    validate_email_payload_encryption()
    with get_rabbitmq_connection() as connection:
        channel=connection.channel()
        declare_email_queues(channel)
        channel.confirm_delivery()
        channel.basic_qos(prefetch_count=1)
        channel.basic_consume(
            queue=EMAIL_QUEUE,
            on_message_callback=write_email,
            auto_ack=False,
        )
        logger.info("Invitation email worker started")
        channel.start_consuming()
if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    main()