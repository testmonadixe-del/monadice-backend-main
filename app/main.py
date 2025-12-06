from fastapi import FastAPI
from sqlalchemy import text
from fastapi.middleware.cors import CORSMiddleware
from app.core.database import engine, Base
from app.models.users import User
from app.services.blockchain_service import get_web3
from app.routes import auth, bet, factory, oracle_routes, user_points, verify_campaign, verify_crypto_bet, verify_sport_bet, verify_sports_campaign
from openai import OpenAI
import os
import ssl
import certifi
import requests  
from app.scheduler.crypto_verifier import crypto_verification_scheduler
import asyncio



# ==============================================================
# ✅ Unified Startup System Check
# ==============================================================

def system_check():
    print("\n🔍 Running system startup checks...")

    # ==========================================================
    # 1️⃣ Check Database Connection
    # ==========================================================
    try:
        with engine.connect() as conn:
            conn.execute(text("SELECT 1"))
        print("✅ Database connected successfully.")
    except Exception as e:
        print(f"❌ Database connection failed: {e}")

    # ==========================================================
    # 2️⃣ Check Web3 Connection
    # ==========================================================
    try:
        w3 = get_web3()
        chain_id = w3.eth.chain_id
        print(f"✅ Web3 connected: {w3.is_connected()} (chainId={chain_id}) via {os.getenv('RPC_URL')}")
    except Exception as e:
        print(f"❌ Web3 connection failed: {e}")

    # ==========================================================
    # 3️⃣ Check OpenAI API Key
    # ==========================================================
    api_key = os.getenv("OPENAI_API_KEY")
    if not api_key:
        print("❌ OPENAI_API_KEY missing.")
    else:
        try:
            os.environ['SSL_CERT_FILE'] = certifi.where()
            os.environ["OPENAI_HTTP_CLIENT"] = "requests"

            client = OpenAI(api_key=api_key)
            client.models.retrieve("gpt-4o-mini", timeout=10)

            print("✅ OpenAI API key is valid and active.")
        except Exception as e:
            print(f"❌ OpenAI API key verification failed: {e}")

    # ==========================================================
    # 4️⃣ Cloudflare R2 Storage Check
    # ==========================================================
    print("\n📦 Checking Cloudflare R2 Storage...")

    R2_ACCOUNT   = os.getenv("CLOUDFLARE_ACCOUNT_ID")
    R2_BUCKET    = os.getenv("CLOUDFLARE_R2_BUCKET")
    R2_ENDPOINT  = os.getenv("CLOUDFLARE_R2_ENDPOINT")
    R2_ACCESS_ID = os.getenv("CLOUDFLARE_R2_ACCESS_KEY_ID")
    R2_SECRET    = os.getenv("CLOUDFLARE_R2_SECRET_ACCESS_KEY")

    # ---- validate env variables ----
    missing = []
    if not R2_ACCOUNT: missing.append("CLOUDFLARE_ACCOUNT_ID")
    if not R2_BUCKET: missing.append("CLOUDFLARE_R2_BUCKET")
    if not R2_ENDPOINT: missing.append("CLOUDFLARE_R2_ENDPOINT")
    if not R2_ACCESS_ID: missing.append("CLOUDFLARE_R2_ACCESS_KEY_ID")
    if not R2_SECRET: missing.append("CLOUDFLARE_R2_SECRET_ACCESS_KEY")

    if missing:
        print(f"❌ Missing Cloudflare R2 env variables: {', '.join(missing)}")
    else:
        try:
            # Make a signed request to list objects
            import boto3
            from botocore.client import Config

            s3 = boto3.client(
                "s3",
                endpoint_url=R2_ENDPOINT,
                aws_access_key_id=R2_ACCESS_ID,
                aws_secret_access_key=R2_SECRET,
                config=Config(signature_version="s3v4"),
                region_name="auto",
            )

            # try listing bucket (lightweight)
            s3.list_objects_v2(Bucket=R2_BUCKET, MaxKeys=1)

            print(f"✅ Cloudflare R2 connected (bucket={R2_BUCKET}).")
        except Exception as e:
            print(f"❌ Cloudflare R2 connection FAILED: {e}")

    print("\n🚀 System startup check complete.\n")


# ==============================================================
# ✅ FastAPI App Initialization
# ==============================================================
app = FastAPI(title="Monadice Backend")



# CORS configuration
app.add_middleware(
    CORSMiddleware,
    allow_origins=[
        "http://localhost:3000",
        "http://127.0.0.1:3000",
        "https://monadice.netlify.app",
        "https://www.monadice.xyz",
        "https://app.monadice.xyz",
    ],
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# Include routers
app.include_router(auth.router)
app.include_router(user_points.router)
app.include_router(factory.router)
app.include_router(bet.router)
app.include_router(verify_campaign.router)
app.include_router(verify_sports_campaign.router)
app.include_router(oracle_routes.router)
app.include_router(verify_crypto_bet.router)


# Auto-create tables (for local dev)
Base.metadata.create_all(bind=engine)


# ==============================================================
# ✅ Root & Utility Routes
# ==============================================================
@app.get("/")
def root():
    return {"message": "Welcome to Monadice Backend"}

# ==============================================================
# ✅ Run system checks on startup
# ==============================================================
@app.on_event("startup")
def startup_event():
    system_check()
    asyncio.create_task(crypto_verification_scheduler())

