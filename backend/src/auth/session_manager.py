import secrets
import time
from threading import Lock
from fastapi import HTTPException
from config.settings import OAUTH_TRANSACTION_TTL

transactions={}
pending_logins={}
oidc_transactions={}
lock=Lock()
MAX_TRANSACTIONS=1000
LOGIN_TTL=300

def create_link(user_id,session_id,version):
    state=secrets.token_urlsafe(32)
    binder=secrets.token_urlsafe(32)
    now=time.monotonic()
    with lock:
        expired=[key for key,tx in transactions.items() if tx["expiry"]<=now]
        for key in expired:
            transactions.pop(key,None)
        if len(transactions)>=MAX_TRANSACTIONS:
            raise HTTPException(503,"Too many pending requests")
        transactions[state]={
            "user_id":user_id,
            "session_id":session_id,
            "version":version,
            "binder":binder,
            "expiry":now+OAUTH_TRANSACTION_TTL
        }
    return state,binder

def consume_link(state,binder):
    with lock:
        tx=transactions.get(state)
        if not tx or tx["expiry"]<=time.monotonic():
            transactions.pop(state,None)
            raise HTTPException(400,"Invalid or expired linking request")
        if not binder or not secrets.compare_digest(binder,tx["binder"]):
            raise HTTPException(400,"Invalid linking session")
        return transactions.pop(state)

def create_google_login(user_id,version):
    ticket=secrets.token_urlsafe(32)
    binder=secrets.token_urlsafe(32)
    now=time.monotonic()
    with lock:
        expired=[key for key,tx in pending_logins.items() if tx["expiry"]<=now]
        for key in expired:
            pending_logins.pop(key,None)
        if len(pending_logins)>=MAX_TRANSACTIONS:
            raise HTTPException(503,"Too many pending logins")
        pending_logins[ticket]={
            "user_id":user_id,
            "version":version,
            "binder":binder,
            "expiry":now+LOGIN_TTL
        }
    return ticket,binder

def consume_google_login(ticket,binder):
    with lock:
        tx=pending_logins.get(ticket)
        if not tx or tx["expiry"]<=time.monotonic():
            pending_logins.pop(ticket,None)
            raise HTTPException(400,"Invalid or expired login")
        if not binder or not secrets.compare_digest(binder,tx["binder"]):
            raise HTTPException(400,"Invalid login session")
        return pending_logins.pop(ticket)

def create_oidc_transaction(state,nonce,verifier,redirect_uri):
    binder=secrets.token_urlsafe(32)
    now=time.monotonic()
    with lock:
        expired=[key for key,tx in oidc_transactions.items() if tx["expiry"]<=now]
        for key in expired:
            oidc_transactions.pop(key,None)
        if len(oidc_transactions)>=MAX_TRANSACTIONS:
            raise HTTPException(503,"Too many pending OIDC requests")
        if state in oidc_transactions:
            raise HTTPException(409,"Duplicate OIDC transaction")
        oidc_transactions[state]={
            "nonce":nonce,
            "code_verifier":verifier,
            "redirect_uri":redirect_uri,
            "binder":binder,
            "expiry":now+OAUTH_TRANSACTION_TTL
        }
    return binder

def consume_oidc_transaction(state,binder):
    with lock:
        tx=oidc_transactions.get(state)
        if not tx or tx["expiry"]<=time.monotonic():
            oidc_transactions.pop(state,None)
            raise HTTPException(400,"Invalid or expired OIDC transaction")
        if not binder or not secrets.compare_digest(binder,tx["binder"]):
            raise HTTPException(400,"Invalid OIDC browser session")
        return oidc_transactions.pop(state)

oidc_pending_logins={}

def create_oidc_login(user_id,version,provider_token):
    ticket=secrets.token_urlsafe(32)
    binder=secrets.token_urlsafe(32)
    now=time.monotonic()
    with lock:
        expired=[
            key for key,tx in oidc_pending_logins.items()
            if tx["expiry"]<=now
        ]
        for key in expired:
            oidc_pending_logins.pop(key,None)
        if len(oidc_pending_logins)>=MAX_TRANSACTIONS:
            raise HTTPException(503,"Too many pending OIDC logins")
        oidc_pending_logins[ticket]={
            "user_id":user_id,
            "version":version,
            "provider_token":provider_token,
            "binder":binder,
            "expiry":now+LOGIN_TTL
        }
    return ticket,binder

def consume_oidc_login(ticket,binder):
    with lock:
        tx=oidc_pending_logins.get(ticket)
        if not tx or tx["expiry"]<=time.monotonic():
            oidc_pending_logins.pop(ticket,None)
            raise HTTPException(400,"Invalid or expired OIDC login")
        if not binder or not binder.isascii():
            raise HTTPException(400,"Invalid OIDC browser session")
        if not secrets.compare_digest(binder,tx["binder"]):
            raise HTTPException(400,"Invalid OIDC browser session")
        return oidc_pending_logins.pop(ticket)