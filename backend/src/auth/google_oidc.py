import secrets
import hashlib
import base64
import httpx
from urllib.parse import urlencode,urlsplit
from fastapi import HTTPException
from config.settings import GOOGLE_CLIENT_ID,GOOGLE_CLIENT_SECRET,GOOGLE_OIDC_REDIRECT_URI,GOOGLE_DISCOVERY_URL,GOOGLE_SCOPES,VALID_ISSUERS

async def get_google_metadata():
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response=await client.get(GOOGLE_DISCOVERY_URL)
            response.raise_for_status()
            metadata=response.json()
    except (httpx.HTTPError,ValueError):
        raise HTTPException(502,"Unable to retrieve Google metadata")

    if not isinstance(metadata,dict):
        raise HTTPException(502,"Invalid Google metadata")
    if metadata.get("issuer") not in VALID_ISSUERS:
        raise HTTPException(502,"Invalid Google issuer")
    endpoints={
        "authorization_endpoint":{"accounts.google.com"},
        "token_endpoint":{"oauth2.googleapis.com"},
        "userinfo_endpoint":{"openidconnect.googleapis.com"},
        "jwks_uri":{"www.googleapis.com"}
    }
    for key,hosts in endpoints.items():
        value=metadata.get(key)
        if not isinstance(value,str):
            raise HTTPException(502,"Missing Google endpoint")
        url=urlsplit(value)
        if url.scheme!="https" or url.hostname not in hosts or url.username or url.password:
            raise HTTPException(502,"Invalid Google endpoint")

    if "S256" not in metadata.get("code_challenge_methods_supported",[]):
        raise HTTPException(502,"Google PKCE support unavailable")

    return metadata

def generate_state():
    return secrets.token_urlsafe(32)

def generate_nonce():
    return secrets.token_urlsafe(32)

def generate_pkce():
    verifier=secrets.token_urlsafe(64)
    digest=hashlib.sha256(verifier.encode("ascii")).digest()
    challenge=base64.urlsafe_b64encode(digest).decode("ascii").rstrip("=")
    return verifier,challenge

def build_authorization_url(metadata,state,nonce,challenge):
    params={
        "client_id":GOOGLE_CLIENT_ID,
        "redirect_uri":GOOGLE_OIDC_REDIRECT_URI,
        "response_type":"code",
        "scope":GOOGLE_SCOPES,
        "state":state,
        "nonce":nonce,
        "code_challenge":challenge,
        "code_challenge_method":"S256",
        "prompt":"select_account"
    }
    return metadata["authorization_endpoint"]+"?"+urlencode(params)

async def exchange_code(metadata,code,verifier,redirect_uri):
    data={
        "client_id":GOOGLE_CLIENT_ID,
        "client_secret":GOOGLE_CLIENT_SECRET,
        "code":code,
        "code_verifier":verifier,
        "redirect_uri":redirect_uri,
        "grant_type":"authorization_code"
    }

    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response=await client.post(
                metadata["token_endpoint"],
                data=data,
                headers={"Accept":"application/json"}
            )
    except httpx.HTTPError:
        raise HTTPException(502,"Google token exchange unavailable")
    if response.status_code==400:
        raise HTTPException(400,"Google rejected authorization code")
    if response.status_code!=200:
        raise HTTPException(502,"Google token exchange failed")
    try:
        tokens=response.json()
    except ValueError:
        raise HTTPException(502,"Invalid Google token response")
    if not isinstance(tokens,dict):
        raise HTTPException(502,"Invalid Google token response")
    access_token=tokens.get("access_token")
    if not isinstance(access_token,str) or not access_token or not access_token.isascii():
        raise HTTPException(502,"Invalid Google access token")
    if not isinstance(tokens.get("id_token"),str) or not tokens["id_token"]:
        raise HTTPException(502,"Google ID token missing")
    if str(tokens.get("token_type","")).lower()!="bearer":
        raise HTTPException(502,"Invalid Google token type")
    return tokens

async def get_userinfo(metadata,access_token):
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response=await client.get(
                metadata["userinfo_endpoint"],
                headers={
                    "Authorization":f"Bearer {access_token}",
                    "Accept":"application/json"
                }
            )
            response.raise_for_status()
            userinfo=response.json()
    except (httpx.HTTPError,ValueError):
        raise HTTPException(502,"Unable to retrieve Google UserInfo")
    if not isinstance(userinfo,dict):
        raise HTTPException(502,"Invalid Google UserInfo")
    if not isinstance(userinfo.get("sub"),str) or not userinfo["sub"]:
        raise HTTPException(401,"Google UserInfo subject missing")
    return userinfo

def validate_userinfo(claims,userinfo):
    if claims["sub"]!=userinfo.get("sub"):
        raise HTTPException(401,"Google UserInfo subject mismatch")
    email=userinfo.get("email")
    if not isinstance(email,str) or email.lower()!=claims["email"].lower():
        raise HTTPException(401,"Google UserInfo email mismatch")
    if userinfo.get("email_verified") is not True:
        raise HTTPException(403,"Google UserInfo email not verified")
    return {
        "iss":"https://accounts.google.com",
        "sub":claims["sub"],
        "email":claims["email"].strip().lower(),
        "email_verified":True,
        "name":userinfo.get("name"),
        "picture":userinfo.get("picture")
    }

async def revoke_google_token(token):
    if not token:
        return False
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response=await client.post(
                "https://oauth2.googleapis.com/revoke",
                data={"token":token},
                headers={
                    "Content-Type":"application/x-www-form-urlencoded"
                }
            )
        return response.status_code==200
    except httpx.HTTPError:
        return False