from string import Template
from html import escape
import os
import ssl
import smtplib
from pathlib import Path
from dotenv import load_dotenv
from email.message import EmailMessage
from email.utils import formataddr

load_dotenv(Path(__file__).resolve().parents[2]/".env")

SMTP_HOST = os.getenv("SMTP_HOST","smtp.gmail.com")
SMTP_PORT = int(os.getenv("SMTP_PORT","587"))
SMTP_EMAIL = os.getenv("SMTP_EMAIL")
SMTP_PASSWORD = os.getenv("SMTP_PASSWORD")
SMTP_SENDER_NAME = os.getenv("SMTP_SENDER_NAME","SNIP_ALPHA")
SMTP_ENABLED = os.getenv("SMTP_ENABLED","false").lower()=="true"
SMTP_TIMEOUT = int(os.getenv("SMTP_TIMEOUT","10"))

def send_email(to_email:str,subject:str,body:str,html_body:str|None=None):
    if not SMTP_ENABLED:
        return {"status":"mock","message":"Email delivery simulated"}

    if not SMTP_EMAIL or not SMTP_PASSWORD:
        raise RuntimeError("SMTP credentials are not configured")

    message = EmailMessage()
    message["From"] = formataddr((SMTP_SENDER_NAME,SMTP_EMAIL))
    message["To"] = to_email
    message["Subject"] = subject
    message.set_content(body)

    if html_body:
        message.add_alternative(html_body,subtype="html")

    try:
        with smtplib.SMTP(SMTP_HOST,SMTP_PORT,timeout=SMTP_TIMEOUT) as server:
            server.ehlo()
            server.starttls(context=ssl.create_default_context())
            server.ehlo()
            server.login(SMTP_EMAIL,SMTP_PASSWORD)
            server.send_message(message)
        return {"status":"sent","message":"Email accepted by SMTP server"}
    except (smtplib.SMTPException,OSError) as exc:
        raise RuntimeError("Email delivery failed") from exc

TEMPLATE_DIR = Path(__file__).resolve().parents[1]/"templates"

def render_template(template_name:str,**data):
    allowed = {
        "email_otp.html","invitation.html",
        "password_reset_otp.html","password_reset_link.html"
    }
    if template_name not in allowed:
        raise ValueError("Invalid email template")

    content = (TEMPLATE_DIR/template_name).read_text(encoding="utf-8")
    safe_data = {key:escape(str(value),quote=True) for key,value in data.items()}
    return Template(content).substitute(safe_data)