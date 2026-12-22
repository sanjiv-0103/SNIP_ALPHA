import os
from pathlib import Path

from dotenv import load_dotenv

load_dotenv(Path(__file__).resolve().parents[2]/".env")


_DEFAULT_LINK_TRASH_RETENTION_SECONDS=30*24*60*60
LINK_TRASH_RETENTION_SECONDS=int(
    os.getenv(
        "LINK_TRASH_RETENTION_SECONDS",
        str(_DEFAULT_LINK_TRASH_RETENTION_SECONDS),
    )
)

if LINK_TRASH_RETENTION_SECONDS<1:
    raise ValueError("LINK_TRASH_RETENTION_SECONDS must be positive")
