import os
import json
from uuid import uuid4
from pathlib import Path
import pika
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parents[2]/".env")
CLICK_QUEUE="clicks.write"
REPORT_QUEUE="reports.generate"
REPORT_DLQ="reports.build.dlq"
LINK_SHARE_QUEUE="links.shared"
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