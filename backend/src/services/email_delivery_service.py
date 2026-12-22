import base64
import hashlib
import json
import logging
import os
from datetime import datetime,timedelta,timezone
from cryptography.fernet import Fernet
from dotenv import load_dotenv
from fastapi import HTTPException
from sqlalchemy import select
from pathlib import Path
from auth.database import EmailLog,Invitation,SessionLocal
from auth.tenant_context import set_email_worker_context,set_tenant_context
from services.audit_service import create_audit
from services.rabbitmq_service import (
    EMAIL_RETRY_DELAYS,
    publish_email_dead_letter,
    publish_email_message,
    publish_email_retry,
)
logger=logging.getLogger(__name__)
MAX_EMAIL_ATTEMPTS=4
EMAIL_PRIORITY_DEFAULT=5
EMAIL_PRIORITY_OTP=10
load_dotenv(Path(__file__).resolve().parents[2]/".env")
def _cipher():
    secret=os.getenv("EMAIL_PAYLOAD_ENCRYPTION_KEY") or os.getenv("JWT_SECRET_KEY")
    if not secret:
        raise RuntimeError(
            "Configure EMAIL_PAYLOAD_ENCRYPTION_KEY or the API JWT_SECRET_KEY for email payload encryption"
        )
    key=hashlib.sha256(("snip-email-log:"+secret).encode()).digest()
    return Fernet(base64.urlsafe_b64encode(key))
def validate_email_payload_encryption():
    _cipher()

def _encrypt_payload(payload):
    encoded=json.dumps(payload,separators=(",",":")).encode()
    return _cipher().encrypt(encoded).decode()

def _decrypt_payload(value):
    return json.loads(_cipher().decrypt(value.encode()))

def enqueue_otp_email(db,user,idempotency_key,payload):
    set_tenant_context(db,user)
    record=EmailLog(
        tenant_id=user.tenant_id,
        invitation_id=None,
        actor_user_id=user.user_id,
        idempotency_key=idempotency_key,
        recipient_email=payload["to_email"],
        subject=payload["subject"],
        payload_ciphertext=_encrypt_payload(payload),
        status="QUEUED",
        priority=EMAIL_PRIORITY_OTP,
    )
    db.add(record)
    db.commit()
    try:
        publish_email_message(
            record.email_log_id,
            record.tenant_id,
            record.actor_user_id,
            priority=record.priority,
            generation=record.retry_generation,
        )
    except Exception as exc:
        record.status="FAILED"
        record.last_error="Email could not be queued"
        db.commit()
        logger.exception("Could not queue OTP email %s",record.email_log_id)
        raise RuntimeError("OTP email could not be queued") from exc
    return record

def enqueue_invitation_email(db,invitation,payload):
    record=EmailLog(
        tenant_id=invitation.tenant_id,
        invitation_id=invitation.invitation_id,
        actor_user_id=invitation.invited_by,
        idempotency_key=f"invitation:{invitation.invitation_id}",
        recipient_email=invitation.email,
        subject=payload["subject"],
        payload_ciphertext=_encrypt_payload(payload),
        status="QUEUED",
        priority=EMAIL_PRIORITY_DEFAULT,
    )
    db.add(record)
    db.commit()
    try:
        publish_email_message(
            record.email_log_id,
            record.tenant_id,
            record.actor_user_id,
            priority=record.priority,
            generation=record.retry_generation,
        )
    except Exception as exc:
        record.status="FAILED"
        record.last_error="Email could not be queued"
        db.commit()
        logger.exception("Could not queue invitation email %s",record.email_log_id)
        raise HTTPException(
            503,"Invitation was saved, but its email could not be queued"
        ) from exc
    return {
        "message":"Invitation email queued",
        "invitation_id":invitation.invitation_id,
        "expires_in_hours":int((invitation.expires_at-invitation.created_at).total_seconds()//3600),
    }


def list_email_logs(session,db,limit=50):
    set_tenant_context(db,session.user)
    rows=db.scalars(
        select(EmailLog)
        .where(
            EmailLog.tenant_id==session.user.tenant_id,
            EmailLog.invitation_id.is_not(None),
        )
        .order_by(EmailLog.created_at.desc(),EmailLog.email_log_id.desc())
        .limit(limit)
    ).all()
    return [_email_log_response(row) for row in rows]


def _email_log_response(row):
    return {
        "email_log_id":row.email_log_id,
        "invitation_id":row.invitation_id,
        "recipient_email":row.recipient_email,
        "subject":row.subject,
        "status":row.status,
        "priority":row.priority,
        "attempt_count":row.attempt_count,
        "total_attempts":row.total_attempts,
        "retry_generation":row.retry_generation,
        "last_error":row.last_error,
        "last_attempt_at":row.last_attempt_at,
        "next_attempt_at":row.next_attempt_at,
        "sent_at":row.sent_at,
        "created_at":row.created_at,
    }

def _invitation_expired(expires_at):
    if expires_at.tzinfo is None or expires_at.utcoffset() is None:
        expires_at=expires_at.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc)>=expires_at.astimezone(timezone.utc)


def retry_email_log(email_log_id,session,db):
    set_tenant_context(db,session.user)
    row=db.scalar(
        select(EmailLog)
        .where(
            EmailLog.email_log_id==email_log_id,
            EmailLog.tenant_id==session.user.tenant_id,
        )
        .with_for_update()
    )
    if not row:
        raise HTTPException(404,"Email log not found")
    if row.invitation_id is None:
        raise HTTPException(409,"Only invitation emails can be manually retried")
    if row.status!="FAILED":
        raise HTTPException(409,"Only failed emails can be retried")
    invitation=db.scalar(
        select(Invitation).where(
            Invitation.invitation_id==row.invitation_id,
            Invitation.tenant_id==row.tenant_id,
        )
    )
    if (
        not invitation
        or invitation.accepted_at is not None
        or invitation.revoked_at is not None
        or _invitation_expired(invitation.expires_at)
    ):
        raise HTTPException(409,"The invitation is no longer active")
    if not row.payload_ciphertext:
        raise HTTPException(409,"The email content is no longer available")

    row.status="QUEUED"
    row.attempt_count=0
    row.retry_generation+=1
    row.next_attempt_at=None
    create_audit(
        db,session.user.tenant_id,session.user.user_id,
        "INVITATION_EMAIL_RETRIED",
        reason=str(row.email_log_id),
    )
    db.commit()
    try:
        publish_email_message(
            row.email_log_id,
            row.tenant_id,
            row.actor_user_id,
            priority=row.priority,
            generation=row.retry_generation,
        )
    except Exception as exc:
        row.status="FAILED"
        row.last_error="Email could not be queued"
        db.commit()
        logger.exception("Could not queue manual email retry %s",row.email_log_id)
        raise HTTPException(503,"Email retry could not be queued") from exc
    return {"message":"Email retry queued","email_log_id":row.email_log_id}
def _publish_retry(row,attempt):
    delay=EMAIL_RETRY_DELAYS[attempt]
    row.status="RETRYING"
    row.next_attempt_at=datetime.now(timezone.utc)+timedelta(seconds=delay)

def process_email_attempt(event,send_email):
    email_log_id=int(event["email_log_id"])
    tenant_id=int(event["tenant_id"])
    actor_user_id=int(event["actor_user_id"])
    attempt=int(event["attempt"])
    generation=int(event["generation"])

    with SessionLocal() as db:
        set_email_worker_context(db,tenant_id,actor_user_id)
        row=db.scalar(
            select(EmailLog)
            .where(
                EmailLog.email_log_id==email_log_id,
                EmailLog.tenant_id==tenant_id,
                EmailLog.actor_user_id==actor_user_id,
            )
            .with_for_update()
        )
        if not row or generation!=row.retry_generation:
            return "duplicate"
        if row.status=="SENT":
            return "duplicate"
        if row.status=="FAILED":
            if attempt==row.attempt_count:
                publish_email_dead_letter(
                    row.email_log_id,row.tenant_id,row.actor_user_id,
                    attempt,row.priority,row.retry_generation,
                )
                return "dead_lettered"
            return "duplicate"
        if attempt==row.attempt_count and row.status=="RETRYING":
            next_attempt=attempt+1
            publish_email_retry(
                row.email_log_id,row.tenant_id,row.actor_user_id,
                next_attempt,row.priority,row.retry_generation,
            )
            return "retry_scheduled"
        if attempt!=row.attempt_count+1:
            raise ValueError("Email attempt is not the next expected delivery")
        if not row.payload_ciphertext:
            raise ValueError("Email payload is unavailable")

        payload=_decrypt_payload(row.payload_ciphertext)
        row.attempt_count=attempt
        row.total_attempts+=1
        row.last_attempt_at=datetime.now(timezone.utc)
        try:
            send_email(**payload)
        except Exception:
            row.last_error="SMTP delivery failed"
            if attempt>=MAX_EMAIL_ATTEMPTS:
                row.status="FAILED"
                row.next_attempt_at=None
                db.commit()
                publish_email_dead_letter(
                    row.email_log_id,row.tenant_id,row.actor_user_id,
                    attempt,row.priority,row.retry_generation,
                )
                return "failed"

            next_attempt=attempt+1
            _publish_retry(row,next_attempt)
            db.commit()
            publish_email_retry(
                row.email_log_id,row.tenant_id,row.actor_user_id,
                next_attempt,row.priority,row.retry_generation,
            )
            return "retry_scheduled"
        row.status="SENT"
        row.sent_at=datetime.now(timezone.utc)
        row.last_error=None
        row.next_attempt_at=None
        row.payload_ciphertext=None
        db.commit()
        return "sent"