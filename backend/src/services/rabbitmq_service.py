import os
import json
import math
from datetime import datetime,timedelta,timezone
from uuid import uuid4
from pathlib import Path
import pika
from dotenv import load_dotenv
from config.link_retention import LINK_TRASH_RETENTION_SECONDS
load_dotenv(Path(__file__).resolve().parents[2]/".env")
CLICK_QUEUE="clicks.write"
REPORT_QUEUE="reports.generate"
REPORT_DLQ="reports.build.dlq"
LINK_SHARE_QUEUE="links.shared"
LINK_TRASH_EXPIRY_QUEUE="links.trash.expire"
LINK_TRASH_EXPIRY_DELAY_QUEUE="links.trash.expire.delay"
LINK_TRASH_EXPIRY_DLQ="links.trash.expire.dlq"
EMAIL_QUEUE="email.send"
EMAIL_RETRY_QUEUES={
    2:"email.retry.10s",
    3:"email.retry.60s",
    4:"email.retry.600s",
}
EMAIL_RETRY_DELAYS={2:10,3:60,4:600}
EMAIL_DLQ="email.dlq"
EMAIL_MAX_PRIORITY=10
def get_rabbitmq_connection():
    url=os.environ["RABBITMQ_URL"]
    params=pika.URLParameters(url)
    params.blocked_connection_timeout=10
    return pika.BlockingConnection(params)
def declare_click_queue(channel):
    return channel.queue_declare(
        queue=CLICK_QUEUE,
        durable=True
    )

def declare_report_queue(channel):
    result=channel.queue_declare(
        queue=REPORT_QUEUE,
        durable=True
    )
    channel.queue_declare(
        queue=REPORT_DLQ,
        durable=True
    )
    return result

def declare_link_share_queue(channel):
    return channel.queue_declare(
        queue=LINK_SHARE_QUEUE,
        durable=True,
    )

def declare_link_trash_expiry_queues(channel):
    channel.queue_declare(
        queue=LINK_TRASH_EXPIRY_DLQ,
        durable=True,
    )
    channel.queue_declare(
        queue=LINK_TRASH_EXPIRY_QUEUE,
        durable=True,
        arguments={
            "x-dead-letter-exchange":"",
            "x-dead-letter-routing-key":LINK_TRASH_EXPIRY_DLQ,
        },
    )
    channel.queue_declare(
        queue=LINK_TRASH_EXPIRY_DELAY_QUEUE,
        durable=True,
        arguments={
            "x-dead-letter-exchange":"",
            "x-dead-letter-routing-key":LINK_TRASH_EXPIRY_QUEUE,
        },
    )

def publish_link_trash_expiry(tenant_id,link_id,trashed_at):
    if tenant_id<1 or link_id<1:
        raise ValueError("Tenant and link IDs must be positive")
    if trashed_at.tzinfo is None or trashed_at.utcoffset() is None:
        raise ValueError("Trash timestamp must be timezone-aware")
    if LINK_TRASH_RETENTION_SECONDS<1:
        raise ValueError("LINK_TRASH_RETENTION_SECONDS must be positive")

    trashed_at=trashed_at.astimezone(timezone.utc)
    expires_at=trashed_at+timedelta(seconds=LINK_TRASH_RETENTION_SECONDS)
    ttl_ms=max(
        1,
        math.ceil((expires_at-datetime.now(timezone.utc)).total_seconds()*1000),
    )
    event={
        "tenant_id":tenant_id,
        "link_id":link_id,
        "trashed_at":trashed_at.isoformat(),
        "expires_at":expires_at.isoformat(),
    }
    with get_rabbitmq_connection() as connection:
        channel=connection.channel()
        declare_link_trash_expiry_queues(channel)
        channel.confirm_delivery()
        channel.basic_publish(
            exchange="",
            routing_key=LINK_TRASH_EXPIRY_DELAY_QUEUE,
            body=json.dumps(event).encode(),
            properties=pika.BasicProperties(
                delivery_mode=2,
                content_type="application/json",
                message_id=f"link-expiry:{tenant_id}:{link_id}:{trashed_at.isoformat()}",
                expiration=str(ttl_ms),
            ),
            mandatory=True,
        )
    return event

def declare_email_queues(channel):
    channel.queue_declare(
        queue=EMAIL_QUEUE,
        durable=True,
        arguments={"x-max-priority":EMAIL_MAX_PRIORITY},
    )
    for attempt,queue_name in EMAIL_RETRY_QUEUES.items():
        channel.queue_declare(
            queue=queue_name,
            durable=True,
            arguments={
                "x-message-ttl":EMAIL_RETRY_DELAYS[attempt]*1000,
                "x-dead-letter-exchange":"",
                "x-dead-letter-routing-key":EMAIL_QUEUE,
                "x-max-priority":EMAIL_MAX_PRIORITY,
            },
        )
    channel.queue_declare(
        queue=EMAIL_DLQ,
        durable=True,
        arguments={"x-max-priority":EMAIL_MAX_PRIORITY},
    )

def _publish_email_event(queue_name,email_log_id,tenant_id,actor_user_id,attempt,generation,priority):
    if not 0<=priority<=EMAIL_MAX_PRIORITY:
        raise ValueError(f"Email priority must be between 0 and {EMAIL_MAX_PRIORITY}")
    event={
        "email_log_id":email_log_id,
        "tenant_id":tenant_id,
        "actor_user_id":actor_user_id,
        "attempt":attempt,
        "generation":generation,
    }
    with get_rabbitmq_connection() as connection:
        channel=connection.channel()
        declare_email_queues(channel)
        channel.confirm_delivery()
        channel.basic_publish(
            exchange="",
            routing_key=queue_name,
            body=json.dumps(event).encode(),
            properties=pika.BasicProperties(
                delivery_mode=2,
                content_type="application/json",
                message_id=f"email:{email_log_id}:{generation}:{attempt}",
                priority=priority,
            ),
            mandatory=True,
        )
    return event

def publish_email_message(email_log_id,tenant_id,actor_user_id,priority=5,generation=0):
    return _publish_email_event(
        EMAIL_QUEUE,email_log_id,tenant_id,actor_user_id,1,generation,priority
    )

def publish_email_retry(email_log_id,tenant_id,actor_user_id,attempt,priority=5,generation=0):
    queue_name=EMAIL_RETRY_QUEUES.get(attempt)
    if not queue_name:
        raise ValueError(f"No email retry queue configured for attempt {attempt}")
    return _publish_email_event(
        queue_name,email_log_id,tenant_id,actor_user_id,attempt,generation,priority
    )

def publish_email_dead_letter(email_log_id,tenant_id,actor_user_id,attempt,priority=5,generation=0):
    return _publish_email_event(
        EMAIL_DLQ,email_log_id,tenant_id,actor_user_id,attempt,generation,priority
    )

def publish_report(report_id,tenant_id,requested_by):
    with get_rabbitmq_connection() as connection:
        channel=connection.channel()
        declare_report_queue(channel)
        channel.confirm_delivery()
        channel.basic_publish(
            exchange="",
            routing_key=REPORT_QUEUE,
            body=json.dumps({
                "report_id":report_id,
                "tenant_id":tenant_id,
                "requested_by":requested_by,
            }).encode(),
            properties=pika.BasicProperties(
                delivery_mode=2,
                content_type="application/json",
                message_id=str(report_id),
                headers={"x-report-attempt":0},
            ),
            mandatory=True
        )
def publish_click(link_id,clicked_at,event_id=None):
    event_id=event_id or str(uuid4())
    event={
        "event_id":event_id,
        "link_id":link_id,
        "clicked_at":clicked_at.isoformat()
    }
    with get_rabbitmq_connection() as connection:
        channel=connection.channel()
        declare_click_queue(channel)
        channel.confirm_delivery()
        channel.basic_publish(
            exchange="",
            routing_key=CLICK_QUEUE,
            body=json.dumps(event).encode(),
            properties=pika.BasicProperties(
                delivery_mode=2,
                content_type="application/json",
                message_id=event_id
            ),
            mandatory=True
        )
    return event_id

def publish_link_share_notification(tenant_id,event_id,actor_user_id):
    event={
        "event_id":event_id,
        "tenant_id":tenant_id,
        "actor_user_id":actor_user_id,
    }
    with get_rabbitmq_connection() as connection:
        channel=connection.channel()
        declare_link_share_queue(channel)
        channel.confirm_delivery()
        channel.basic_publish(
            exchange="",
            routing_key=LINK_SHARE_QUEUE,
            body=json.dumps(event).encode(),
            properties=pika.BasicProperties(
                delivery_mode=2,
                content_type="application/json",
                message_id=event_id,
            ),
            mandatory=True,
        )
    return event_id