import json
import logging
import time

from services.rabbitmq_service import (
    REPORT_QUEUE,
    declare_report_queue,
    get_rabbitmq_connection,
)
from services.report_service import generate_report


logger=logging.getLogger(__name__)


def write_report(channel,method,properties,body):
    try:
        event=json.loads(body)
        report_id=int(event["report_id"])
        time.sleep(0.2)
        generate_report(report_id)
        channel.basic_ack(delivery_tag=method.delivery_tag)
        logger.info("Processed report: %s",report_id)
    except Exception:
        logger.exception("Report processing failed")
        raise


def main():
    with get_rabbitmq_connection() as connection:
        channel=connection.channel()
        declare_report_queue(channel)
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
