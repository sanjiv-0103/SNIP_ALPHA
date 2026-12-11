import os
import pyotp
import qrcode
import base64
from io import BytesIO
from pathlib import Path
from dotenv import load_dotenv
from cryptography.fernet import Fernet

load_dotenv(Path(__file__).resolve().parents[2]/".env")

cipher = Fernet(os.environ["MFA_ENCRYPTION_KEY"].encode())

def generate_mfa_secret():
    return pyotp.random_base32()

def encrypt_secret(secret:str):
    return cipher.encrypt(secret.encode()).decode()

def decrypt_secret(secret:str):
    return cipher.decrypt(secret.encode()).decode()

def verify_totp(secret:str,code:str):
    return pyotp.TOTP(secret).verify(code,valid_window=1)

def generate_mfa_uri(secret:str,email:str):
    return pyotp.TOTP(secret).provisioning_uri(
        name=email,issuer_name="SNIP_ALPHA"
    )

def generate_qr_code(uri:str):
    image = qrcode.make(uri)
    buffer = BytesIO()
    image.save(buffer,format="PNG")
    return base64.b64encode(buffer.getvalue()).decode()