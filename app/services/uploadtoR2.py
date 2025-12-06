import os
import uuid
import boto3
from botocore.client import Config

BUCKET = os.getenv("CLOUDFLARE_R2_BUCKET")
ENDPOINT = os.getenv("CLOUDFLARE_R2_ENDPOINT")
PUBLIC_URL = os.getenv("CLOUDFLARE_R2_PUBLIC_URL")
ACCESS_KEY = os.getenv("CLOUDFLARE_R2_ACCESS_KEY_ID")
SECRET_KEY = os.getenv("CLOUDFLARE_R2_SECRET_ACCESS_KEY")

# Create S3 (R2) client
s3 = boto3.client(
    "s3",
    endpoint_url=ENDPOINT,
    aws_access_key_id=ACCESS_KEY,
    aws_secret_access_key=SECRET_KEY,
    config=Config(signature_version="s3v4"),
    region_name="auto",
)


def upload_png_to_r2(file_path: str) -> str:
    """
    Upload a PNG file from local disk to Cloudflare R2
    and return the public URL.
    """

    # unique filename
    file_name = f"banner_{uuid.uuid4().hex}.png"

    try:
        with open(file_path, "rb") as f:
            s3.put_object(
                Bucket=BUCKET,
                Key=file_name,
                Body=f,
                ContentType="image/png"
            )
    except Exception as e:
        raise Exception(f"R2 upload failed: {str(e)}")

    # return public link
    return f"{PUBLIC_URL}/{file_name}"