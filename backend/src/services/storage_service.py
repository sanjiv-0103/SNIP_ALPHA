import io
import os
from datetime import timedelta

from minio import Minio
from minio.error import MinioException, S3Error
from urllib3.exceptions import HTTPError


def get_minio_client():
    endpoint = os.getenv("MINIO_ENDPOINT")
    access_key = os.getenv("MINIO_ACCESS_KEY")
    secret_key = os.getenv("MINIO_SECRET_KEY")

    if not endpoint or not access_key or not secret_key:
        raise RuntimeError("MinIO configuration is incomplete")

    return Minio(
        endpoint,
        access_key=access_key,
        secret_key=secret_key,
        secure=os.getenv("MINIO_SECURE", "false").lower() == "true",
    )


def get_qr_bucket():
    bucket = os.getenv("MINIO_BUCKET")
    if not bucket:
        raise RuntimeError("MINIO_BUCKET is not configured")
    return bucket


def ensure_qr_bucket(client=None):
    client = client or get_minio_client()
    bucket = get_qr_bucket()
    if not client.bucket_exists(bucket):
        client.make_bucket(bucket)
    return bucket


def upload_qr_png(link_id, png_bytes):
    client = get_minio_client()
    bucket = ensure_qr_bucket(client)
    object_name = f"qr/{link_id}.png"

    client.put_object(
        bucket,
        object_name,
        io.BytesIO(png_bytes),
        length=len(png_bytes),
        content_type="image/png",
    )
    image_url = client.presigned_get_object(
        bucket,
        object_name,
        expires=timedelta(days=7),
    )
    return object_name, image_url


def delete_qr_png(link_id):
    client = get_minio_client()
    bucket = get_qr_bucket()
    client.remove_object(bucket, f"qr/{link_id}.png")


def upload_report(report_id, tenant_id, file_bytes, file_format="csv"):
    client=get_minio_client()
    bucket=ensure_qr_bucket(client)
    content_types={
        "csv":"text/csv",
        "pdf":"application/pdf",
    }
    if file_format not in content_types:
        raise ValueError("Unsupported report format")
    object_name=f"reports/{tenant_id}/{report_id}.{file_format}"
    client.put_object(
        bucket,
        object_name,
        io.BytesIO(file_bytes),
        length=len(file_bytes),
        content_type=content_types[file_format],
    )
    download_url=client.presigned_get_object(
        bucket,
        object_name,
        expires=timedelta(days=7),
    )
    return object_name,download_url


def get_report_download_url(object_name):
    client=get_minio_client()
    bucket=get_qr_bucket()
    return client.presigned_get_object(
        bucket,
        object_name,
        expires=timedelta(days=7),
    )


MINIO_ERRORS = (MinioException, S3Error, HTTPError, OSError, RuntimeError)
