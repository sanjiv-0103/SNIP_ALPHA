import os,jwt,secrets,hashlib
from pathlib import Path
from datetime import datetime,timedelta,timezone
from dotenv import load_dotenv
from pwdlib import PasswordHash

load_dotenv(Path(__file__).resolve().parents[2]/".env")

SECRET_KEY = os.getenv("JWT_SECRET_KEY")
ALGORITHM = "HS256"
ACCESS_TOKEN_MINUTES = 15
REFRESH_TOKEN_DAYS = 7

if not SECRET_KEY or len(SECRET_KEY)<32:
    raise RuntimeError("Configure a strong JWT_SECRET_KEY")

password_hash = PasswordHash.recommended()

def hash_password(password:str):
    return password_hash.hash(password)
def verify_password(password:str,hashed_pass:str):
    return password_hash.verify(password,hashed_pass)
DUMMY_HASH = hash_password(secrets.token_urlsafe(32))
def create_access_token(user_id:int,tenant_id:int,session_id:int):
    now = datetime.now(timezone.utc)
    payload = {
        "sub":str(user_id),
        "tenant_id":tenant_id,
        "sid":session_id,
        "type":"access",
        "iat":now,
        "exp":now+timedelta(minutes=ACCESS_TOKEN_MINUTES),
        "iss":"SNIP_ALPHA",
        "aud":"SNIP_ALPHA_API",
        "jti":secrets.token_hex(16)
    }
    return jwt.encode(payload,SECRET_KEY,algorithm=ALGORITHM)
def create_refresh_token():
    return secrets.token_urlsafe(32)
def hash_token(token:str):
    return hashlib.sha256(token.encode()).hexdigest()


def decode_access_token(token:str):
    payload = jwt.decode(
        token,SECRET_KEY,algorithms=[ALGORITHM],
        issuer="SNIP_ALPHA",audience="SNIP_ALPHA_API",
        options={"require":["sub","exp","iat","iss","aud","sid","tenant_id","type","jti"]}
    )
    if payload["type"]!="access":
        raise jwt.InvalidTokenError("Invalid token type")
    return payload