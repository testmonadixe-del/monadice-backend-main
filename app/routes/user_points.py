from fastapi import APIRouter, Depends
from sqlalchemy.orm import Session
from pydantic import BaseModel

from app.models.campaign import Campaign
from app.models.users import User
from app.services.points_helper import add_points
from app.core.deps import get_db
from sqlalchemy import func

router = APIRouter(prefix="/points", tags=["Points"])

class CreatePointsRequest(BaseModel):
    user_wallet: str
    campaign_address: str

@router.post("/createUserPoints")
def create_user_points(payload: CreatePointsRequest, db: Session = Depends(get_db)):

    user_wallet = payload.user_wallet.lower().strip()
    campaign_address = payload.campaign_address.lower().strip()

    # HARDCODED VALUE
    points = 20  

    # 1) validate campaign exists
    campaign = (
        db.query(Campaign)
        .filter(func.lower(Campaign.campaign_address) == campaign_address)
        .first()
    )

    if not campaign:
        return {
            "success": False,
            "message": "Invalid campaign_address (not found in database)."
        }

    # 2) wallet must match the creator of this campaign
    if campaign.creator_wallet.lower() != user_wallet:
        return {
            "success": False,
            "message": "Wallet does not match campaign creator — unauthorized."
        }

    # ------------------------------
    # ⭐ NEW: Find user_id from wallet
    # ------------------------------
    user = db.query(User).filter(
        func.lower(User.wallet_address) == user_wallet
    ).first()

    if not user:
        return {
            "success": False,
            "message": "User not found for this wallet."
        }

    # 3) prevent double reward
    if getattr(campaign, "creation_points_given", False):
        return {
            "success": False,
            "message": "Creation points already awarded for this campaign."
        }

    # -------------------------------
    # ⭐ Award points using user_id
    # -------------------------------
    total_points = add_points(db, user.id, points)

    # 5) mark the campaign as rewarded
    campaign.creation_points_given = True
    db.commit()

    return {
        "success": True,
        "message": "Points awarded.",
        "user_id": user.id,
        "wallet": user.wallet_address,
        "campaign_address": campaign_address,
        "points_added": points,
        "total_points": total_points
    }