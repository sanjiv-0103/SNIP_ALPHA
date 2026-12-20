import unittest
from datetime import datetime,timedelta,timezone
from unittest.mock import patch

from fastapi import HTTPException
from fastapi.testclient import TestClient
from sqlalchemy import create_engine,func,select
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool

from auth.database import Base,LinkClick,LinkShare,ShortLink,get_db
from main import app
from services.link_cleanup_service import cleanup_expired_links
from services.link_service import resolve_short_link


class LinkRetentionTests(unittest.TestCase):
    def setUp(self):
        self.engine=create_engine(
            "sqlite+pysqlite:///:memory:",
            connect_args={"check_same_thread":False},
            poolclass=StaticPool
        )
        Base.metadata.create_all(self.engine)
        self.db=Session(self.engine)

    def tearDown(self):
        self.db.close()
        self.engine.dispose()

    def _link(self,slug,deleted_at=None):
        link=ShortLink(
            tenant_id=1,
            created_by=1,
            slug=slug,
            destination_url="https://example.com/retained",
            is_active=True,
            deleted_at=deleted_at
        )
        self.db.add(link)
        self.db.flush()
        return link

    def test_deleted_link_is_gone_and_restoring_enables_redirect(self):
        link=self._link("retention-1",datetime.now(timezone.utc))
        self.db.commit()
        app.dependency_overrides[get_db]=lambda:self.db
        try:
            with (
                patch(
                    "services.link_service.check_redirect_rate_limit",
                    return_value=(True,0)
                ),
                TestClient(app,follow_redirects=False) as client
            ):
                deleted=client.get(f"/{link.slug}")
                self.assertEqual(deleted.status_code,410)

                link.deleted_at=None
                self.db.commit()
                restored=client.get(f"/{link.slug}")
                self.assertEqual(restored.status_code,302)
                self.assertEqual(
                    restored.headers["location"],
                    "https://example.com/retained"
                )
        finally:
            app.dependency_overrides.clear()

    def test_cleanup_removes_only_links_older_than_thirty_days(self):
        frozen_now=datetime(2026,12,20,tzinfo=timezone.utc)
        expired=self._link(
            "retention-2",frozen_now-timedelta(days=30)
        )
        expired_slug=expired.slug
        expired_id=expired.link_id
        retained=self._link(
            "retention-3",frozen_now-timedelta(days=30)+timedelta(seconds=1)
        )
        active=self._link("retention-4")
        self.db.add_all([
            LinkClick(link_id=expired.link_id),
            LinkClick(link_id=retained.link_id),
            LinkShare(
                tenant_id=1,
                link_id=expired.link_id,
                user_id=1,
                created_by=1,
                expires_at=frozen_now+timedelta(days=1)
            )
        ])
        self.db.commit()

        deleted_count=cleanup_expired_links(self.db,now=frozen_now)

        self.assertEqual(deleted_count,1)
        self.assertIsNone(self.db.get(ShortLink,expired_id))
        self.assertIsNotNone(self.db.get(ShortLink,retained.link_id))
        self.assertIsNotNone(self.db.get(ShortLink,active.link_id))
        self.assertEqual(
            self.db.scalar(select(func.count(LinkClick.click_id))),
            1
        )
        self.assertEqual(
            self.db.scalar(select(func.count(LinkShare.share_id))),
            0
        )

        with self.assertRaises(HTTPException) as missing:
            resolve_short_link(expired_slug,self.db)
        self.assertEqual(missing.exception.status_code,404)

    def test_cleanup_rejects_naive_clock_values(self):
        with self.assertRaises(ValueError):
            cleanup_expired_links(
                self.db,
                now=datetime(2026,12,20)
            )


if __name__=="__main__":
    unittest.main()
