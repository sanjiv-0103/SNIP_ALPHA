"""Opt-in AC15 and AC16 tests against the configured PostgreSQL and RabbitMQ."""

import json
import os
import subprocess
import tempfile
import time
import unittest
from datetime import datetime, timezone
from pathlib import Path
from uuid import uuid4

import pika
from sqlalchemy import delete, func, select, text

from auth.database import LinkClick, SessionLocal, ShortLink, User, engine
from auth.tenant_context import set_public_redirect_context, set_tenant_context
from services.rabbitmq_service import (
    CLICK_QUEUE,
    declare_click_queue,
    get_rabbitmq_connection,
    publish_click,
)


REPOSITORY_ROOT = Path(__file__).resolve().parents[2]
WORKER_CONTAINER = "snip-click-worker"
BATCH_SIZE = 100
REPLAY_BATCH_SIZE = 5000
WAIT_SECONDS = 30


def _docker(*arguments):
    result = subprocess.run(
        ["docker", *arguments],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        timeout=30,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(
            f"docker {' '.join(arguments)} failed: {result.stderr.strip()}"
        )
    return result.stdout.strip()


def _worker_running():
    return _docker(
        "inspect", "--format", "{{.State.Running}}", WORKER_CONTAINER
    ) == "true"


def _event_counts(event_ids):
    with SessionLocal() as db:
        set_public_redirect_context(db)
        rows = db.execute(
            select(LinkClick.event_id, func.count(LinkClick.click_id))
            .where(LinkClick.event_id.in_(event_ids))
            .group_by(LinkClick.event_id)
        ).all()
    return {event_id: count for event_id, count in rows}


def _queue_ready_count():
    with get_rabbitmq_connection() as connection:
        channel = connection.channel()
        return channel.queue_declare(
            queue=CLICK_QUEUE,
            passive=True,
        ).method.message_count


def _writer_is_waiting_on_click_insert():
    with engine.connect() as connection:
        return connection.execute(
            text(
                "SELECT EXISTS ("
                "SELECT 1 FROM pg_stat_activity "
                "WHERE datname = current_database() "
                "AND state = 'active' "
                "AND wait_event_type = 'Lock' "
                "AND query ILIKE 'INSERT INTO link_clicks%'"
                ")"
            )
        ).scalar_one()


def _wait_for(description, predicate, timeout=WAIT_SECONDS):
    deadline = time.monotonic() + timeout
    while time.monotonic() < deadline:
        if predicate():
            return
        time.sleep(0.1)
    raise AssertionError(f"Timed out waiting for {description}")


def _create_test_link(test_case, prefix):
    with SessionLocal() as db:
        user = db.scalar(
            select(User)
            .where(User.is_active.is_(True))
            .order_by(User.user_id)
            .limit(1)
        )
        if user is None:
            test_case.fail(f"{prefix} needs an existing active user for its temporary link")
        set_tenant_context(db, user)
        link = ShortLink(
            tenant_id=user.tenant_id,
            created_by=user.user_id,
            slug=f"{prefix}-{uuid4().hex[:12]}",
            destination_url=f"https://example.com/{prefix}",
        )
        db.add(link)
        db.commit()
        return link.link_id, user.user_id


def _delete_test_link(link_id, user_id):
    with SessionLocal() as db:
        user = db.get(User, user_id)
        if user is not None:
            set_tenant_context(db, user)
            db.execute(delete(ShortLink).where(ShortLink.link_id == link_id))
            db.commit()


def _publish_dump(dump_path, published_ids):
    with get_rabbitmq_connection() as connection:
        channel = connection.channel()
        declare_click_queue(channel)
        channel.confirm_delivery()
        with dump_path.open("rb") as dump:
            for line in dump:
                body = line.rstrip(b"\r\n")
                event = json.loads(body)
                event_id = event["event_id"]
                channel.basic_publish(
                    exchange="",
                    routing_key=CLICK_QUEUE,
                    body=body,
                    properties=pika.BasicProperties(
                        delivery_mode=2,
                        content_type="application/json",
                        message_id=event_id,
                    ),
                    mandatory=True,
                )
                published_ids.append(event_id)


def _processed_event_occurrences(event_id):
    result = subprocess.run(
        ["docker", "logs", "--tail", "20000", WORKER_CONTAINER],
        cwd=REPOSITORY_ROOT,
        capture_output=True,
        text=True,
        timeout=60,
        check=False,
    )
    if result.returncode:
        raise RuntimeError(f"docker logs failed: {result.stderr.strip()}")
    logs = result.stdout + result.stderr
    return logs.count(f"Processed click event: {event_id}")


@unittest.skipUnless(
    os.getenv("RUN_AC15_INTEGRATION") == "1",
    "Set RUN_AC15_INTEGRATION=1 to kill and restart the local click writer.",
)
class ClickWriterRecoveryTests(unittest.TestCase):
    def test_killing_writer_mid_batch_preserves_exactly_one_row_per_click(self):
        if not _worker_running():
            self.fail(f"{WORKER_CONTAINER} must be running before AC15 starts")
        if _queue_ready_count() != 0:
            self.fail(f"{CLICK_QUEUE} must be empty before AC15 starts")

        with SessionLocal() as db:
            user = db.scalar(
                select(User)
                .where(User.is_active.is_(True))
                .order_by(User.user_id)
                .limit(1)
            )
            if user is None:
                self.fail("AC15 needs an existing active user for its temporary link")
            set_tenant_context(db, user)
            link = ShortLink(
                tenant_id=user.tenant_id,
                created_by=user.user_id,
                slug=f"ac15-{uuid4().hex[:12]}",
                destination_url="https://example.com/ac15",
            )
            db.add(link)
            db.commit()
            link_id = link.link_id
            user_id = user.user_id

        event_ids = [str(uuid4()) for _ in range(BATCH_SIZE)]
        clicked_at = datetime.now(timezone.utc)
        initial_count = BATCH_SIZE // 5
        preloaded_ids = event_ids[:initial_count]
        lock_connection = None
        lock_transaction = None
        worker_killed = False
        published_ids = []
        try:
            for event_id in preloaded_ids:
                publish_click(link_id, clicked_at, event_id)
                published_ids.append(event_id)

            _wait_for(
                "the initial click events to be committed",
                lambda: len(_event_counts(preloaded_ids)) == initial_count,
            )

            lock_connection = engine.connect()
            lock_transaction = lock_connection.begin()
            lock_connection.execute(text("LOCK TABLE link_clicks IN ACCESS EXCLUSIVE MODE"))

            in_flight_ids = preloaded_ids + event_ids[initial_count:]
            for event_id in in_flight_ids:
                publish_click(link_id, clicked_at, event_id)
                published_ids.append(event_id)

            _wait_for(
                "the writer to block on its in-flight click insert",
                _writer_is_waiting_on_click_insert,
            )

            _docker("kill", "--signal", "KILL", WORKER_CONTAINER)
            worker_killed = True
            exit_code = _docker(
                "inspect", "--format", "{{.State.ExitCode}}", WORKER_CONTAINER
            )
            self.assertEqual(exit_code, "137", "the worker was not SIGKILLed")

            lock_transaction.rollback()
            lock_transaction = None
            lock_connection.close()
            lock_connection = None

            _docker("start", WORKER_CONTAINER)
            worker_killed = False

            def batch_recovered():
                return (
                    len(_event_counts(event_ids)) == BATCH_SIZE
                    and _queue_ready_count() == 0
                )

            _wait_for("all clicks to persist after restart", batch_recovered, 60)

            counts = _event_counts(event_ids)
            duplicates = sum(count - 1 for count in counts.values() if count > 1)
            missing = BATCH_SIZE - len(counts)
            print(
                "AC15 result: "
                f"unique_clicks={BATCH_SIZE} "
                f"published_deliveries={len(published_ids)} "
                f"persisted_records={sum(counts.values())} "
                f"duplicates={duplicates} "
                f"missing={missing}"
            )
            self.assertEqual(duplicates, 0)
            self.assertEqual(missing, 0)
        finally:
            if lock_transaction is not None:
                lock_transaction.rollback()
            if lock_connection is not None:
                lock_connection.close()
            if worker_killed and not _worker_running():
                _docker("start", WORKER_CONTAINER)

            if published_ids:
                delivered_ids = set(published_ids)
                _wait_for(
                    "published clicks to finish before fixture cleanup",
                    lambda: (
                        len(_event_counts(delivered_ids)) == len(delivered_ids)
                        and _queue_ready_count() == 0
                    ),
                    60,
                )

            with SessionLocal() as db:
                user = db.get(User, user_id)
                if user is not None:
                    set_tenant_context(db, user)
                    db.execute(delete(ShortLink).where(ShortLink.link_id == link_id))
                    db.commit()


class ClickWriterReplayTests(unittest.TestCase):
    @unittest.skipUnless(
        os.getenv("RUN_AC16_INTEGRATION") == "1",
        "Set RUN_AC16_INTEGRATION=1 to publish and replay 5,000 real click messages.",
    )
    def test_replaying_5000_processed_messages_does_not_change_row_counts(self):
        if not _worker_running():
            self.fail(f"{WORKER_CONTAINER} must be running before AC16 starts")
        if _queue_ready_count() != 0:
            self.fail(f"{CLICK_QUEUE} must be empty before AC16 starts")

        link_id, user_id = _create_test_link(self, "ac16")
        published_ids = []
        try:
            with tempfile.TemporaryDirectory(prefix="ac16-clicks-") as temp_dir:
                dump_path = Path(temp_dir) / "clicks.jsonl"
                clicked_at = datetime.now(timezone.utc).isoformat()
                event_ids = [str(uuid4()) for _ in range(REPLAY_BATCH_SIZE)]
                with dump_path.open("w", encoding="utf-8", newline="\n") as dump:
                    for event_id in event_ids:
                        event = {
                            "event_id": event_id,
                            "link_id": link_id,
                            "clicked_at": clicked_at,
                        }
                        dump.write(
                            json.dumps(event, separators=(",", ":")) + "\n"
                        )

                self.assertEqual(len(set(event_ids)), REPLAY_BATCH_SIZE)
                self.assertEqual(len(dump_path.read_bytes().splitlines()), REPLAY_BATCH_SIZE)
                self.assertEqual(_event_counts(event_ids), {})

                _publish_dump(dump_path, published_ids)
                last_event_id = event_ids[-1]
                _wait_for(
                    "the initial 5,000 messages to be processed and acknowledged",
                    lambda: (
                        _queue_ready_count() == 0
                        and _processed_event_occurrences(last_event_id) >= 1
                    ),
                    300,
                )

                before_replay = _event_counts(event_ids)
                before_replay_rows = sum(before_replay.values())

                _publish_dump(dump_path, published_ids)
                _wait_for(
                    "the replayed 5,000 messages to be processed and acknowledged",
                    lambda: (
                        _queue_ready_count() == 0
                        and _processed_event_occurrences(last_event_id) >= 2
                    ),
                    300,
                )

                after_replay = _event_counts(event_ids)
                after_replay_rows = sum(after_replay.values())
                duplicates = sum(
                    count - 1 for count in after_replay.values() if count > 1
                )
                missing = REPLAY_BATCH_SIZE - len(after_replay)
                print(
                    "AC16 result: "
                    f"unique_messages={REPLAY_BATCH_SIZE} "
                    f"published_deliveries={len(published_ids)} "
                    f"rows_before_replay={before_replay_rows} "
                    f"rows_after_replay={after_replay_rows} "
                    f"row_delta={after_replay_rows - before_replay_rows} "
                    f"duplicates={duplicates} "
                    f"missing={missing}"
                )

                self.assertEqual(before_replay_rows, REPLAY_BATCH_SIZE)
                self.assertTrue(all(count == 1 for count in before_replay.values()))
                self.assertEqual(after_replay, before_replay)
                self.assertEqual(duplicates, 0)
                self.assertEqual(missing, 0)
        finally:
            if published_ids:
                if not _worker_running():
                    _docker("start", WORKER_CONTAINER)
                delivered_ids = set(published_ids)
                last_published_id = published_ids[-1]
                expected_occurrences = published_ids.count(last_published_id)
                _wait_for(
                    "published AC16 messages to finish before fixture cleanup",
                    lambda: (
                        len(_event_counts(delivered_ids)) == len(delivered_ids)
                        and _queue_ready_count() == 0
                        and _processed_event_occurrences(last_published_id)
                        >= expected_occurrences
                    ),
                    300,
                )
            _delete_test_link(link_id, user_id)


if __name__ == "__main__":
    unittest.main()
