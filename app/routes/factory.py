# app/routers/factory_routes.py

from app.core.auth import get_current_user
from app.core.database import SessionLocal
from app.models.bets import Bet
from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.deps import get_db
from app.models.campaign import Campaign, CampaignState
from app.models.campaign_conditions import CampaignCondition
from app.models.users import User
from app.models.verified_draft import VerifiedDraft
from app.services import generate_banner
from app.services.factory_sync import sync_campaigns_from_factory
from app.services.blockchain_service import get_web3
import os, json, time
from sqlalchemy import func
from fastapi import BackgroundTasks
from app.services.banner_job import banner_job


router = APIRouter(prefix="/factory", tags=["Factory"])


CACHE = {}
LIST_CACHE = {}
CACHE_TTL = 10


def serialize_campaign(campaign, db):
    # ---------------------------------------------
    # FIX 1 — Remove typo "c" (should be campaign)
    # FIX 2 — Remove duplicate overwritten variables
    # FIX 3 — Convert DB sums to float before use
    # ---------------------------------------------

    # Query YES bets
    yes_total = db.query(func.sum(Bet.stake))\
        .filter(
            Bet.campaign_address == campaign.campaign_address,
            Bet.side == True
        ).scalar() or 0
    yes_total = float(yes_total)

    # Query NO bets
    no_total = db.query(func.sum(Bet.stake))\
        .filter(
            Bet.campaign_address == campaign.campaign_address,
            Bet.side == False
        ).scalar() or 0
    no_total = float(no_total)

    # Initial pot
    initial_pot = float(campaign.creation_stake or 0)

    # Volume
    volume = yes_total + no_total + initial_pot

    # Total for percentages
    total_sum = yes_total + no_total

    # Percentages
    percent_true = (yes_total / total_sum * 100) if total_sum > 0 else None
    percent_false = (no_total / total_sum * 100) if total_sum > 0 else None

    # Odds
    yes_odds = (volume / yes_total) if yes_total > 0 else None
    no_odds = (volume / no_total) if no_total > 0 else None

    # Resolved flag
    is_resolved = time.time() > campaign.end_time

    return {
        "id": campaign.id,
        "campaign_address": campaign.campaign_address,
        "creator_wallet": campaign.creator_wallet,
        "name": campaign.name,
        "symbol": campaign.symbol,
        "end_time": campaign.end_time,
        "fee_bps": campaign.fee_bps,
        "state": campaign.state.value if hasattr(campaign.state, "value") else campaign.state,

        # Computed
        "creation_stake": initial_pot,
        "resolved": is_resolved,

        "outcome_true": campaign.outcome_true,

        # Totals
        "totalTrue": float(yes_total),
        "totalFalse": float(no_total),
        "totalInitialPot": initial_pot,
        "volume": volume,

        # Odds
        "yes_odds": round(yes_odds, 2) if yes_odds is not None else 50,
        "no_odds": round(no_odds, 2) if no_odds is not None else 50,

        # Percentages
        "percent_true": round(percent_true, 2) if percent_true is not None else 50,
        "percent_false": round(percent_false, 2) if percent_false is not None else 50,
    }


from pydantic import BaseModel

class CreateMarketSchema(BaseModel):
    campaign_address: str
    name: str
    symbol: str
    end_time: int


@router.post("/create-market")
def create_market(
    body: CreateMarketSchema,
    user=Depends(get_current_user),
    db: Session = Depends(get_db)
):

    # Check duplicates
    existing = db.query(Campaign).filter_by(campaign_address=body.campaign_address).first()
    if existing:
        raise HTTPException(status_code=400, detail="Campaign already exists")

    # Manual primary key (autoincrement=False)
    last = db.query(Campaign).order_by(Campaign.id.desc()).first()
    new_id = last.id + 1 if last else 1

    new_campaign = Campaign(
        id=new_id,
        campaign_address=body.campaign_address,
        creator_wallet=user.wallet_address,
        name=body.name,
        symbol=body.symbol,
        end_time=body.end_time,

        # Force defaults
        fee_bps=200,
        creation_stake=1.0,
        state=CampaignState.open,
        creation_points_given=False,
        outcome_true=None,
        banner_url=None,
        tx_hash=None,        # <= ALWAYS NULL
    )

    db.add(new_campaign)
    db.commit()
    db.refresh(new_campaign)

    return {
        "success": True,
        "campaign_id": new_campaign.id
    }



# -------------------------
# GET ALL CAMPAIGNS
# -------------------------
@router.get("/campaigns")
def get_all_campaigns(db: Session = Depends(get_db)):
    now = time.time()

    # Use cache
    if "data" in LIST_CACHE and now - LIST_CACHE["ts"] < CACHE_TTL:
        return LIST_CACHE["data"]

    campaigns = db.query(Campaign).all()
    serialized = [serialize_campaign(c, db) for c in campaigns]

    LIST_CACHE["data"] = serialized
    LIST_CACHE["ts"] = now

    return serialized


# -------------------------
# GET SINGLE CAMPAIGN
# -------------------------
@router.get("/campaign/{id}")
def get_campaign_by_id(id: int, db: Session = Depends(get_db)):
    campaign = db.query(Campaign).filter(Campaign.id == id).first()
    if not campaign:
        return {"error": "Not found"}

    now = time.time()
    address = campaign.campaign_address

    # Check cache
    if address in CACHE:
        entry = CACHE[address]
        if now - entry["ts"] < CACHE_TTL:
            return entry["data"]

    response = serialize_campaign(campaign, db)

    CACHE[address] = {"data": response, "ts": now}
    return response

# ---------------------------------------------------------
# SYNC FACTORY
# ---------------------------------------------------------
@router.get("/sync")
def sync_factory_events(db: Session = Depends(get_db)):
    sync_campaigns_from_factory(db)

    # Invalidate caches after sync
    CACHE.clear()
    LIST_CACHE.clear()

    return {"status": "sync complete"}



@router.post("/attach-draft")
def attach_verified_draft(
    payload: dict,
    background_tasks: BackgroundTasks,
    db: Session = Depends(get_db),
    current_user = Depends(get_current_user),
):
    campaign_address = payload.get("campaign_address")
    draft_nonce = payload.get("draft_nonce")

    if not campaign_address or draft_nonce is None:
        raise HTTPException(status_code=400, detail="campaign_address and draft_nonce are required.")

    try:
        draft_nonce = int(draft_nonce)
    except:
        raise HTTPException(status_code=400, detail="draft_nonce must be an integer.")

    # ----------------------------------------------
    # 1) Fetch campaign
    # ----------------------------------------------
    campaign = (
        db.query(Campaign)
        .filter(Campaign.campaign_address == campaign_address)
        .first()
    )
    if not campaign:
        raise HTTPException(status_code=404, detail="Campaign not found.")

    # ----------------------------------------------
    # 2) Validate ownership
    # ----------------------------------------------
    if campaign.creator_wallet != current_user.wallet_address:
        raise HTTPException(status_code=403, detail="Not campaign creator.")

    # ----------------------------------------------
    # 3) Prevent double conditions
    # ----------------------------------------------
    existing_cond = (
        db.query(CampaignCondition)
        .filter(CampaignCondition.campaign_address == campaign_address)
        .first()
    )
    if existing_cond:
        raise HTTPException(status_code=400, detail="Campaign already has attached conditions.")

    # ----------------------------------------------
    # 4) Fetch verified draft
    # ----------------------------------------------
    draft = (
        db.query(VerifiedDraft)
        .filter(
            VerifiedDraft.user_wallet == current_user.wallet_address,
            VerifiedDraft.draft_nonce == draft_nonce,
        )
        .first()
    )
    if not draft:
        raise HTTPException(status_code=404, detail="Verified draft not found for this user + nonce.")

    # ----------------------------------------------
    # 5) Create CampaignCondition
    # ----------------------------------------------
    condition = CampaignCondition(
        campaign_address=campaign_address,
        category=draft.category,
        data_source=draft.data_source,
        symbol_or_entity=draft.symbol_or_entity,
        operator=draft.operator,
        target_value=draft.target_value,
        currency=draft.currency,
        end_time=draft.end_time,
        raw_text=draft.raw_text,
        parsed_data=draft.parsed_data,
    )

    db.add(condition)
    db.delete(draft)
    db.commit()
    db.refresh(condition)

    

    # Run banner generation in background (non-blocking)
    #background_tasks.add_task(banner_job, campaign.id, campaign.name)

    # ---------------------------------------------------------
    return {
        "status": "attached",
        "campaign_address": campaign_address,
        "draft_nonce": draft_nonce,
        "condition_id": condition.id,
        "banner_status": "generating_in_background",
    }