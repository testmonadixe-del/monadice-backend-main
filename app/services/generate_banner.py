# app/services/banner_service.py

import os
import base64
import uuid
from io import BytesIO
from openai import OpenAI
from PIL import Image
import boto3
from botocore.client import Config

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))

ACCOUNT_ID = os.getenv("CLOUDFLARE_ACCOUNT_ID")
BUCKET = os.getenv("CLOUDFLARE_R2_BUCKET")
ENDPOINT = os.getenv("CLOUDFLARE_R2_ENDPOINT")
PUBLIC_URL = os.getenv("CLOUDFLARE_R2_PUBLIC_URL")
ACCESS_KEY = os.getenv("CLOUDFLARE_R2_ACCESS_KEY_ID")
SECRET_KEY = os.getenv("CLOUDFLARE_R2_SECRET_ACCESS_KEY")

# S3 client for R2
s3 = boto3.client(
    "s3",
    endpoint_url=ENDPOINT,
    aws_access_key_id=ACCESS_KEY,
    aws_secret_access_key=SECRET_KEY,
    config=Config(signature_version="s3v4"),
    region_name="auto",
)

def generate_banner(title: str):
    """Generate GPT image banner + upload to R2."""
    prompt = f"""
Create a futuristic neon banner for a blockchain prediction market.

Title to display: “{title}”

Rules:
- Colors: neon purple/pink (Monadice brand)
- Style: cyberpunk, vaporwave, glowing gradient
- Centered title in bold clear font
- Dark background with neon effects
- No people, no faces, no logos
"""

    # 1. Generate GPT image
    result = client.images.generate(
        model="gpt-image-1",
        prompt=prompt,
        size="1536x1024"
    )
    img_bytes = base64.b64decode(result.data[0].b64_json)
    img = Image.open(BytesIO(img_bytes))

    # 2. Convert & re-save
    buffer = BytesIO()
    img.save(buffer, format="PNG")
    buffer.seek(0)

    # 3. Upload to Cloudflare R2
    file_name = f"banner_{uuid.uuid4().hex}.png"
    s3.put_object(
        Bucket=BUCKET,
        Key=file_name,
        Body=buffer.getvalue(),
        ContentType="image/png"
    )

    # 4. Return public URL
    return f"{PUBLIC_URL}/{file_name}"