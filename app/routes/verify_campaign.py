from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from sqlalchemy import func
from datetime import datetime, timezone
from app.core.deps import get_db
from app.models.verified_draft import VerifiedDraft
from openai import OpenAI
import json
import os
import ssl
import certifi


router = APIRouter(prefix="/verify-campaign", tags=["Campaign Verification"])

# SSL fixes
os.environ['SSL_CERT_FILE'] = certifi.where()
ssl_context = ssl.create_default_context(cafile=certifi.where())
os.environ["OPENAI_HTTP_CLIENT"] = "requests"

client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))



@router.post("/")
async def verify_campaign(payload: dict, db: Session = Depends(get_db)):
    """
    Validates crypto prediction & stores a verified draft.
    """

    title = payload.get("title")
    end_time = payload.get("end_time")
    user_wallet = payload.get("user_wallet")
    category = payload.get("category", "").lower().strip()

    # ------------------------------
    # Basic validation
    # ------------------------------
    if not title or not end_time or not user_wallet or not category:
        raise HTTPException(
            status_code=400,
            detail="Missing title, end_time, user_wallet, or category."
        )

    if category != "crypto":
        raise HTTPException(status_code=400, detail="Only 'crypto' is supported.")

    # Validate end_time format
    try:
        user_end_ts = int(datetime.fromisoformat(end_time.replace("Z", "+00:00")).timestamp())
    except Exception:
        raise HTTPException(
            status_code=400,
            detail="Invalid end_time format. Use ISO UTC like 2025-10-28T23:59:00Z."
        )

    # ------------------------------
    # GPT VALIDATION
    # ------------------------------
    prompt = f"""
You are an expert oracle validator for crypto prediction markets.

Your only job:
Validate measurable crypto predictions like:
- BTC above 100K
- ETH less than 2500
- SOL > 500
- XRP under 1.2
- MONAD above 0.02

Rules:
1. Extract:
   - symbol_or_entity (any crypto symbol, BTC, ETH, SOL and etc)
   - operator ("greater_than" or "less_than")
   - target_value (numeric)
   - currency = "USD"
   - adjusted_end_time (same unless invalid)

2. Understand natural language:
   "above", "over", "greater than" → greater_than  
   "below", "under", "less than" → less_than  
   "100K", "100k", "100,000" → 100000  

If valid, return EXACT JSON:
{{
  "verifiable": true,
  "category": "crypto",
  "data_source": "coingecko",
  "symbol_or_entity": "BTC",
  "operator": "greater_than",
  "target_value": 100000,
  "currency": "USD"
}}

If NOT measurable:
{{
  "verifiable": false,
  "reason": "Statement not measurable."
}}
"""

    try:
        completion = client.chat.completions.create(
            model="gpt-4o-mini",
            messages=[
                {"role": "system", "content": "You validate crypto prediction markets."},
                {"role": "user", "content": prompt + f"\n\nUser title: {title}"},
            ],
            temperature=0,
        )

        reply = completion.choices[0].message.content.strip()

        try:
            data = json.loads(reply)
        except:
            data = {"verifiable": False, "reason": "Invalid AI JSON response."}

        if not data.get("verifiable", False):
            return {
                "verified": False,
                "message": data.get("reason", "Statement not measurable.")
            }

    except Exception as e:
        raise HTTPException(status_code=500, detail=f"GPT validation error: {e}")

    # ------------------------------
    # NONCE GENERATION
    # ------------------------------
    last_nonce = (
        db.query(func.max(VerifiedDraft.draft_nonce))
        .filter(VerifiedDraft.user_wallet == user_wallet)
        .scalar()
    ) or 0

    new_nonce = last_nonce + 1

    # Delete ONLY the previous draft
    if last_nonce > 0:
        db.query(VerifiedDraft).filter(
            VerifiedDraft.user_wallet == user_wallet,
            VerifiedDraft.draft_nonce == last_nonce
        ).delete()
        db.commit()

    # ------------------------------
    # SAVE VERIFIED DRAFT
    # ------------------------------
    draft = VerifiedDraft(
        user_wallet=user_wallet,
        draft_nonce=new_nonce,
        category="crypto",
        data_source=data.get("data_source", "coingecko"),
        symbol_or_entity=data.get("symbol_or_entity"),
        operator=data.get("operator"),
        target_value=data.get("target_value"),
        currency=data.get("currency", "USD"),
        end_time=user_end_ts,        # <-- ALWAYS user's time
        raw_text=title,
        parsed_data=data,
    )

    db.add(draft)
    db.commit()

    return {
        "verified": True,
        "message": "Draft saved. You may deploy your campaign.",
        "draft_nonce": new_nonce,
        "parsed": data
    }