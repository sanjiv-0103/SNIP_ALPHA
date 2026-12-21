import json
import logging
import time

import pika

from services.rabbitmq_service import (
    REPORT_DLQ,
    REPORT_QUEUE,
    declare_report_queue,
    get_rabbitmq_connection,
)
from services.report_service import generate_report,mark_report_failed


logger=logging.getLogger(__name__)
MAX_REPORT_ATTEMPTS=3


def write_report(channel,method,properties,body):
    try:
        event=json.loads(body)
        report_id=int(event["report_id"])
        tenant_id=int(event["tenant_id"])
        requested_by=int(event["requested_by"])
        headers=properties.headers or {}
        attempt=int(headers.get("x-report-attempt",0))+1
        time.sleep(0.2)
    except (KeyError,TypeError,ValueError):
        logger.exception("Invalid report message")
        channel.basic_publish(
            exchange="",
            routing_key=REPORT_DLQ,
            body=body,
            properties=pika.BasicProperties(
                delivery_mode=2,
                content_type="application/json",
            ),
            mandatory=True,
        )
        channel.basic_ack(delivery_tag=method.delivery_tag)
        return

    try:
        generate_report(report_id,tenant_id,requested_by)
    except Exception as exc:
        logger.exception("Report processing failed")
        route=REPORT_QUEUE
        if attempt>=MAX_REPORT_ATTEMPTS:
            mark_report_failed(report_id,tenant_id,requested_by,exc)
            route=REPORT_DLQ
        channel.basic_publish(
            exchange="",
            routing_key=route,
            body=body,
            properties=pika.BasicProperties(
                delivery_mode=2,
                content_type="application/json",
                message_id=properties.message_id or str(report_id),
                headers={"x-report-attempt":attempt},
            ),
            mandatory=True,
        )
        channel.basic_ack(delivery_tag=method.delivery_tag)
        logger.warning(
            "Report %s failed attempt %s; routed to %s",
            report_id,
            attempt,
            route,
        )
        return
    channel.basic_ack(delivery_tag=method.delivery_tag)
    logger.info("Processed report: %s",report_id)


def main():
    with get_rabbitmq_connection() as connection:
        channel=connection.channel()
        declare_report_queue(channel)
        channel.confirm_delivery()
        channel.basic_qos(prefetch_count=1)
        channel.basic_consume(
            queue=REPORT_QUEUE,
            on_message_callback=write_report,
            auto_ack=False,
        )
        logger.info("Report worker started")
        channel.start_consuming()


if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    try:
        main()
    except KeyboardInterrupt:
        logger.info("Report worker stopped")
