"""Daily scheduler entry point; run with ``PYTHONPATH=src python -m jobs.purge_expired_links``."""
import logging
from auth.database import SessionLocal
from services.link_cleanup_service import cleanup_expired_links
logger=logging.getLogger(__name__)

def run_cleanup_job()->int:
    with SessionLocal() as db:
        deleted_count=cleanup_expired_links(db)
    logger.info("Permanently deleted %s expired short links",deleted_count)
    return deleted_count

def main()->None:
    try:
        run_cleanup_job()
    except Exception:
        logger.exception("Expired short-link cleanup failed")
        raise
if __name__=="__main__":
    logging.basicConfig(level=logging.INFO)
    main()