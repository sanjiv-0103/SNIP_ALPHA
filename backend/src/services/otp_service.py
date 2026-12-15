import os
import hmac
import hashlib
import secrets
from pathlib import Path
from dotenv import load_dotenv
from datetime import datetime,timedelta,timezone

load_dotenv(Path(__file__).resolve().parents[2]/".env")

OTP_SECRET_KEY = os.getenv("OTP_SECRET_KEY","")
OTP_EXPIRY_MINUTES = int(os.getenv("OTP_EXPIRY_MINUTES","10"))
OTP_MAX_ATTEMPTS = int(os.getenv("OTP_MAX_ATTEMPTS","6"))

if len(OTP_SECRET_KEY)<32:
    raise RuntimeError("Configure a strong OTP_SECRET_KEY")

def generate_otp():
    return f"{secrets.randbelow(1000000):06d}"

def hash_otp(otp:str,user_id:int,purpose:str):
    data = f"{user_id}:{purpose}:{otp}"
    return hmac.new(
        OTP_SECRET_KEY.encode(),
        data.encode(),
        hashlib.sha256
    ).hexdigest()

def verify_otp(otp:str,code_hash:str,user_id:int,purpose:str):
    return hmac.compare_digest(
        hash_otp(otp,user_id,purpose),code_hash
    )

def otp_expiry():
    return datetime.now(timezone.utc)+timedelta(minutes=OTP_EXPIRY_MINUTES)

def is_expired(expires_at:datetime):
    if expires_at.tzinfo is None or expires_at.utcoffset() is None:
        expires_at=expires_at.replace(tzinfo=timezone.utc)
    return datetime.now(timezone.utc)>=expires_at.astimezone(timezone.utc)

def attempts_exceeded(attempts:int):
    return attempts>=OTP_MAX_ATTEMPTS