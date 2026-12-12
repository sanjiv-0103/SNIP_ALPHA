import secrets
import hashlib
import base64
import jwt
import httpx
from fastapi import HTTPException
from jwt.algorithms import RSAAlgorithm
from config.settings import GOOGLE_CLIENT_ID,VALID_ISSUERS

async def get_google_jwks(metadata):
    try:
        async with httpx.AsyncClient(timeout=10.0) as client:
            response=await client.get(metadata["jwks_uri"])
            response.raise_for_status()
            jwks=response.json()
    except (httpx.HTTPError,ValueError):
        raise HTTPException(502,"Unable to retrieve Google signing keys")
    if not isinstance(jwks,dict) or not isinstance(jwks.get("keys"),list):
        raise HTTPException(502,"Invalid Google signing keys")
    return jwks["keys"]

async def validate_id_token(id_token,nonce,metadata,access_token):
    try:
        header=jwt.get_unverified_header(id_token)
    except jwt.PyJWTError:
        raise HTTPException(401,"Invalid Google ID token")
    if header.get("alg")!="RS256":
        raise HTTPException(401,"Unsupported signing algorithm")
    kid=header.get("kid")
    if not isinstance(kid,str) or not kid:
        raise HTTPException(401,"Signing key identifier missing")
    keys=await get_google_jwks(metadata)
    matches=[
        key for key in keys
        if isinstance(key,dict)
        and key.get("kid")==kid
        and key.get("kty")=="RSA"
        and key.get("use","sig")=="sig"
        and key.get("alg","RS256")=="RS256"
    ]
    if len(matches)!=1:
        raise HTTPException(401,"Google signing key not found")
    
    try:
        public_key=RSAAlgorithm.from_jwk(matches[0])
        claims=jwt.decode(
            id_token,
            public_key,
            algorithms=["RS256"],
            audience=GOOGLE_CLIENT_ID,
            leeway=60,
            options={
                "require":["iss","sub","aud","exp","iat","nonce"]
            }
        )
    except (jwt.PyJWTError,ValueError,TypeError,KeyError):
        raise HTTPException(401,"Google ID token validation failed")
    if claims.get("iss") not in VALID_ISSUERS:
        raise HTTPException(401,"Invalid Google issuer")
    audience=claims.get("aud")
    azp=claims.get("azp")
    if isinstance(audience,list) and len(audience)>1:
        if azp!=GOOGLE_CLIENT_ID:
            raise HTTPException(401,"Invalid authorized party")
    if azp is not None and azp!=GOOGLE_CLIENT_ID:
        raise HTTPException(401,"Invalid authorized party")
    returned_nonce=claims.get("nonce")
    if not isinstance(returned_nonce,str) or not returned_nonce.isascii():
        raise HTTPException(401,"Invalid Google nonce")
    if not secrets.compare_digest(returned_nonce,nonce):
        raise HTTPException(401,"Google nonce mismatch")
    subject=claims.get("sub")
    email=claims.get("email")
    if not isinstance(subject,str) or not subject or len(subject)>255:
        raise HTTPException(401,"Invalid Google subject")
    if not isinstance(email,str) or not email.strip() or len(email)>254:
        raise HTTPException(401,"Invalid Google email")
    if claims.get("email_verified") is not True:
        raise HTTPException(403,"Google email is not verified")
    if "at_hash" in claims:
        token_hash=claims["at_hash"]
        digest=hashlib.sha256(access_token.encode("ascii")).digest()
        expected=base64.urlsafe_b64encode(
            digest[:len(digest)//2]
        ).decode("ascii").rstrip("=")
        if not isinstance(token_hash,str) or not token_hash.isascii():
            raise HTTPException(401,"Invalid access token hash")
        if not secrets.compare_digest(token_hash,expected):
            raise HTTPException(401,"Google access token mismatch")
    return claims