import base64
import os
import unittest
from io import BytesIO
from types import SimpleNamespace
from unittest.mock import patch
import zxingcpp
from PIL import Image
from sqlalchemy import create_engine
from sqlalchemy.orm import Session
from sqlalchemy.pool import StaticPool
from auth.database import Base,ShortLink
from services.link_service import link_qr

class LinkQrPayloadTests(unittest.TestCase):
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

    def test_png_decodes_to_public_short_link(self):
        slug="qr-payload"
        link=ShortLink(
            tenant_id=1,
            created_by=1,
            slug=slug,
            destination_url="https://destination.example/original",
            is_active=True
        )
        self.db.add(link)
        self.db.flush()
        session=SimpleNamespace(user=SimpleNamespace(
            tenant_id=1,
            role=SimpleNamespace(role_name="ADMIN")
        ))

        with (
            patch.dict(os.environ,{"PUBLIC_APP_URL":"https://snip.to"}),
            patch(
                "services.link_service.upload_qr_png",
                return_value=(None,None)
            )
        ):
            result=link_qr(link.link_id,session,self.db)

        image_bytes=base64.b64decode(result["image_data_uri"].split(",",1)[1])
        image=Image.open(BytesIO(image_bytes))
        decoded=zxingcpp.read_barcode(image)
        self.assertIsNotNone(decoded)
        self.assertEqual(decoded.text,f"https://snip.to/{slug}")
if __name__=="__main__":
    unittest.main()