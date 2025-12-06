from app.core.auth import get_current_user
from app.models.bets import Bet
from app.models.referral import Referral
from app.models.user_points import UserPoints
from fastapi import APIRouter, HTTPException, Depends
from sqlalchemy.orm import Session
from app.core.deps import get_db
from app.models.users import User
from eth_account.messages import encode_defunct
from eth_account import Account
import secrets, jwt, os, datetime
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select, func
from typing import Optional

from app.services.points_helper import add_points

router = APIRouter(prefix="/auth", tags=["Auth"])

SECRET_KEY = os.getenv("SECRET_KEY", "supersecret")

# ==========================================================
# ✅ Step 1 — Request nonce
# ==========================================================
@router.post("/nonce")
def get_nonce(wallet_address: str, db: Session = Depends(get_db)):
    """
    Generates a new nonce for the provided wallet address and returns
    a professional login message for the user to sign.
    """
    user = db.query(User).filter(User.wallet_address == wallet_address).first()
    nonce = secrets.token_hex(16)

    if not user:
        user = User(wallet_address=wallet_address, nonce=nonce)
        db.add(user)
    else:
        user.nonce = nonce
    db.commit()

    # ✨ Professional, human-readable message for MetaMask signing
    message_text = f"""
Welcome to Monadice 🧊

Click “Sign” to verify ownership of this wallet.
This action will not trigger any blockchain transaction or gas fee.

Security nonce: {nonce}
"""
    return {"nonce": nonce, "message": message_text.strip()}


# ==========================================================
# ✅ Step 2 — Verify signature
# ==========================================================
@router.post("/verify")
def verify_signature(wallet_address: str, signature: str, db: Session = Depends(get_db)):
    """
    Verifies the user's signature for the latest nonce.
    If the wallet is new (no username), ask frontend to create one.
    Otherwise, return JWT directly.
    """
    user = db.query(User).filter(User.wallet_address == wallet_address).first()

    if not user or not user.nonce:
        raise HTTPException(status_code=400, detail="Nonce not found")

    # Recreate message for verification
    message_text = f"""
Welcome to Monadice 🧊

Click “Sign” to verify ownership of this wallet.
This action will not trigger any blockchain transaction or gas fee.

Security nonce: {user.nonce}
"""
    message = encode_defunct(text=message_text.strip())
    recovered_address = Account.recover_message(message, signature=signature)

    if recovered_address.lower() != wallet_address.lower():
        raise HTTPException(status_code=401, detail="Signature verification failed")

    # Reset nonce after verification
    user.nonce = None
    db.commit()

    # 🔍 Check if user has completed profile (username)
    if not user.username:
        return {
            "status": "pending_username",
            "message": "Please create a username to complete registration.",
            "wallet_address": wallet_address
        }

    # 🧠 Issue JWT for returning users
    payload = {
        "wallet_address": wallet_address,
        "exp": datetime.datetime.utcnow() + datetime.timedelta(days=7)
    }
    token = jwt.encode(payload, SECRET_KEY, algorithm="HS256")

    return {
        "status": "success",
        "access_token": token,
        "wallet_address": wallet_address,
        "expires_in_days": 7
    }


@router.post("/create-user")
def create_user(
    wallet_address: str,
    username: str,
    ref_code_used: Optional[str] = None,
    db: Session = Depends(get_db),
):

    # 1. Find existing user
    user = db.query(User).filter_by(wallet_address=wallet_address).first()
    if not user:
        raise HTTPException(404, "Wallet not found")

    # 2. Unique username
    if db.query(User).filter_by(username=username).first():
        raise HTTPException(400, "Username already taken")

        # --- Handle referral ---
    print("🔍 REF CHECK: Starting referral logic")
    print(f"🔹 Incoming ref_code_used = {ref_code_used}")

    if ref_code_used:
        # find the referrer by ref code
        print("🔍 REF CHECK: Looking up referrer by ref_code...")
        referrer = db.query(User).filter_by(ref_code=ref_code_used).first()

        if referrer:
            print(f"✅ REF CHECK: Referrer found → ID={referrer.id}, wallet={referrer.wallet_address}")
        else:
            print("❌ REF CHECK: No user found with this ref code")
        
        # must be real user and not the same person
        if referrer and referrer.id != user.id:

            # check if this user was already referred
            print(f"🔍 REF CHECK: Checking if user {user.id} already referred...")
            existing_ref = db.query(Referral).filter_by(
                referred_user_id=user.id
            ).first()

            if existing_ref:
                print("⚠️ REF CHECK: Referral already exists for this user → SKIPPING referral reward")
            else:
                print("✅ REF CHECK: No existing referral → creating new referral entry")

                # 1️⃣ create referral record
                referral = Referral(
                    referrer_user_id=referrer.id,
                    referred_user_id=user.id
                )
                db.add(referral)
                print("🟦 REF CHECK: Referral entry added to DB session")

                # 2️⃣ give points (via your helper)
                print(f"🎁 REF CHECK: Adding 20 points to referrer user_id={referrer.id}")
                new_total = add_points(db, referrer.id, 20)
                print(f"🎉 REF CHECK: Points updated successfully! New total = {new_total}")

                try:
                    db.commit()
                    print("💾 REF CHECK: DB commit success")
                except Exception as e:
                    print(f"❌ REF CHECK: DB COMMIT FAILED → {e}")
                    db.rollback()
                    print("🔄 REF CHECK: DB rollback applied")
        else:
            print("⚠️ REF CHECK: Invalid referrer or self-referral attempt → SKIPPING referral logic")

    print("🔚 REF CHECK: Referral flow complete\n")
    # 4. Always assign a new referral code to THIS user (if missing)
    if not user.ref_code:
        import uuid
        user.ref_code = str(uuid.uuid4())[:8]   # e.g. "a32f9c1b"

    # 5. Complete registration
    user.username = username
    db.commit()
    db.refresh(user)

    # 6. Return JWT + ref code
    payload = {
        "wallet_address": wallet_address,
        "exp": datetime.datetime.utcnow() + datetime.timedelta(days=7),
    }
    token = jwt.encode(payload, SECRET_KEY, algorithm="HS256")

    return {
        "status": "success",
        "message": "User created successfully.",
        "access_token": token,
        "wallet_address": wallet_address,
        "ref_code": user.ref_code,
        "expires_in_days": 7,
    }

@router.get("/me")
def get_me(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):
    """
    Returns the currently authenticated user's info, including total points.
    """

    user_points = (
        db.query(UserPoints)
        .filter(UserPoints.user_id == current_user.id)
        .first()
    )

    total_points = user_points.total_points if user_points else 0

    return {
        "wallet_address": current_user.wallet_address,
        "username": current_user.username,
        "points": total_points,
    }


@router.get("/my-ref-link")
def get_my_ref_link(
    db: Session = Depends(get_db),
    current_user: User = Depends(get_current_user),
):
    """
    Returns the user's referral link and referral count.
    """

    if not current_user.ref_code:
        return {
            "status": "error",
            "message": "Referral code not found."
        }

    # Build referral link
    ref_link = f"https://app.monadice.xyz/?ref={current_user.ref_code}"

    # Count how many people used this referral
    ref_count = db.query(Referral).filter(
        Referral.referrer_user_id == current_user.id
    ).count()

    return {
        "status": "success",
        "ref_code": current_user.ref_code,
        "ref_link": ref_link,
        "ref_count": ref_count
    }


@router.get("/me/totalClaim")
async def me(
    current_user: User = Depends(get_current_user),
    db: AsyncSession = Depends(get_db)
):
    # Compute total claimed payout
    total_claim_query = db.execute(
        select(func.coalesce(func.sum(Bet.payout), 0))
        .where(Bet.user_wallet == current_user.wallet_address)
        .where(Bet.claimed == True)
    )
    total_claim = total_claim_query.scalar()

    return {
        "wallet_address": current_user.wallet_address,
        "username": current_user.username,
        "total_claim": float(total_claim)
    }