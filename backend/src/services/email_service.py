
import os
import ssl
import smtplib
from string import Template
from html import escape
from pathlib import Path
from dotenv import load_dotenv
from email.message import EmailMessage
from email.utils import formataddr

load_dotenv(Path(__file__).resolve().parents[2]/".env")

SMTP_HOST=os.getenv("SMTP_HOST","smtp.gmail.com")
SMTP_PORT=int(os.getenv("SMTP_PORT","587"))
SMTP_EMAIL=os.getenv("SMTP_EMAIL")
SMTP_PASSWORD=os.getenv("SMTP_PASSWORD")
SMTP_SENDER_NAME=os.getenv("SMTP_SENDER_NAME","SNIP_ALPHA")
SMTP_ENABLED=os.getenv("SMTP_ENABLED","false").lower()=="true"
SMTP_TIMEOUT=int(os.getenv("SMTP_TIMEOUT","10"))
SMTP_USE_TLS=os.getenv("SMTP_USE_TLS","true").lower()=="true"
SMTP_USE_AUTH=os.getenv("SMTP_USE_AUTH","true").lower()=="true"
SMTP_ALLOWED_INSECURE_HOSTS={
    host.strip().lower()
    for host in os.getenv("SMTP_ALLOWED_INSECURE_HOSTS","").split(",")
    if host.strip()
} | {"127.0.0.1","localhost","::1"}

TEMPLATE_DIR=Path(__file__).resolve().parents[1]/"templates"

def send_email(to_email:str,subject:str,body:str,html_body:str|None=None):
    if not SMTP_ENABLED:
        return {"status":"mock","message":"Email delivery simulated"}

    if not SMTP_EMAIL:
        raise RuntimeError("SMTP sender email is not configured")

    if SMTP_USE_AUTH and not SMTP_PASSWORD:
        raise RuntimeError("SMTP password is not configured")

    if SMTP_USE_AUTH and not SMTP_USE_TLS:
        raise RuntimeError("SMTP authentication requires TLS")

    if not SMTP_USE_TLS and SMTP_HOST.lower() not in SMTP_ALLOWED_INSECURE_HOSTS:
        raise RuntimeError("Unencrypted SMTP is restricted to explicitly allowed local hosts")

    message=EmailMessage()
    message["From"]=formataddr((SMTP_SENDER_NAME,SMTP_EMAIL))
    message["To"]=to_email
    message["Subject"]=subject
    message.set_content(body)

    if html_body:
        message.add_alternative(html_body,subtype="html")

    try:
        with smtplib.SMTP(SMTP_HOST,SMTP_PORT,timeout=SMTP_TIMEOUT) as server:
            server.ehlo()

            if SMTP_USE_TLS:
                server.starttls(context=ssl.create_default_context())
                server.ehlo()

            if SMTP_USE_AUTH:
                server.login(SMTP_EMAIL,SMTP_PASSWORD)

            server.send_message(message)

        return {"status":"sent","message":"Email accepted by SMTP server"}

    except (smtplib.SMTPException,OSError):
        raise RuntimeError("Email delivery failed") from None

def render_template(template_name:str,**data):
    allowed={
        "email_otp.html","invitation.html",
        "password_reset_otp.html","password_reset_link.html","link_shared.html"
    }

    if template_name not in allowed:
        raise ValueError("Invalid email template")

    content=(TEMPLATE_DIR/template_name).read_text(encoding="utf-8")
    safe_data={key:escape(str(value),quote=True) for key,value in data.items()}

    return Template(content).substitute(safe_data)
