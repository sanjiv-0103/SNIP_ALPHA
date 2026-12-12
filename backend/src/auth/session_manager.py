import secrets
import time
from threading import Lock
from fastapi import HTTPException
from config.settings import OAUTH_TRANSACTION_TTL
transactions={}
lock=Lock()
MAX_TRANSACTIONS=1000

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