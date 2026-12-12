import os
from pathlib import Path
from dotenv import load_dotenv
load_dotenv(Path(__file__).resolve().parents[2]/".env")

GOOGLE_CLIENT_ID=os.environ["GOOGLE_CLIENT_ID"]
GOOGLE_CLIENT_SECRET=os.environ["GOOGLE_CLIENT_SECRET"]
GOOGLE_REDIRECT_URI=os.environ["GOOGLE_REDIRECT_URI"]
GOOGLE_OIDC_REDIRECT_URI=os.environ["GOOGLE_OIDC_REDIRECT_URI"]
GOOGLE_LINK_REDIRECT_URI=os.environ["GOOGLE_LINK_REDIRECT_URI"]
SESSION_SECRET_KEY=os.environ["SESSION_SECRET_KEY"]
GOOGLE_DISCOVERY_URL="https://accounts.google.com/.well-known/openid-configuration"
GOOGLE_SCOPES="openid email profile"
VALID_ISSUERS={
    "https://accounts.google.com",
    "accounts.google.com"
}
OAUTH_TRANSACTION_TTL=int(os.getenv("OAUTH_TRANSACTION_TTL","600"))
OAUTH_SESSION_TTL=int(os.getenv("OAUTH_SESSION_TTL","3600"))