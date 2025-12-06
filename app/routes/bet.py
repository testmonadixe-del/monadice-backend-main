from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from app.core.deps import get_db
from app.core.auth import get_current_user
from app.models.bets import Bet
from app.models.campaign import Campaign
from app.models.users import User
from app.services.points_helper import add_points

router = APIRouter(prefix="/bet", tags=["Bet"])


# ======================================================
# 🟢 SAVE BET
# ======================================================
@router.post("/save")
def save_bet(
    data: dict,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    required = ["campaign_address", "ticket_id", "side", "stake", "tx_hash"]
    for r in required:
        if r not in data:
            raise HTTPException(400, f"Missing field: {r}")

    campaign = db.query(Campaign).filter_by(
        campaign_address=data["campaign_address"]
    ).first()
    if not campaign:
        raise HTTPException(404, "Campaign not found")

    try:
        ticket_id = int(data["ticket_id"])
    except:
        raise HTTPException(400, "ticket_id must be an integer")

    side = True if str(data["side"]).lower() in ["1", "true"] else False

    existing = db.query(Bet).filter_by(
        ticket_id=ticket_id,
        campaign_address=data["campaign_address"]
    ).first()

    if existing:
        return {"status": "already_saved", "ticket_id": existing.ticket_id}

    bet = Bet(
        user_wallet=current_user.wallet_address,
        campaign_address=data["campaign_address"],
        ticket_id=ticket_id,
        side=side,
        stake=float(data["stake"]),
        tx_hash=data["tx_hash"],
        claimed=False
    )

    db.add(bet)
    db.commit()

    stake_amount = float(data["stake"])

    # ⭐ GIVE POINTS USING USER ID
    add_points(db, current_user.id, stake_amount)

    # ⭐ CREATOR GETS POINTS USING USER ID
    creator = db.query(User).filter_by(wallet_address=campaign.creator_wallet).first()
    if creator:
        creator_points = stake_amount * 2
        add_points(db, creator.id, creator_points)

    return {"status": "saved", "ticket_id": bet.ticket_id}

# ======================================================
# 🟡 CLAIM BET
# ======================================================
@router.post("/claim")
def mark_claimed(
    data: dict,
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db)
):

    required = ["campaign_address", "ticket_id", "payout", "tx_hash"]
    for r in required:
        if r not in data:
            raise HTTPException(400, f"Missing field: {r}")

    try:
        ticket_id = int(data["ticket_id"])
    except:
        raise HTTPException(400, "ticket_id must be an integer")

    bet = db.query(Bet).filter_by(
        ticket_id=ticket_id,
        campaign_address=data["campaign_address"]
    ).first()

    if not bet:
        raise HTTPException(404, "Bet not found")

    if bet.user_wallet != current_user.wallet_address:
        raise HTTPException(403, "Unauthorized")

    if bet.claimed:
        return {"status": "already_claimed", "ticket_id": bet.ticket_id}

    bet.claimed = True
    bet.payout = float(data["payout"])
    bet.claim_tx_hash = data["tx_hash"]

    db.commit()

    payout_amount = float(data["payout"])
    claim_points = payout_amount * 0.5

    # ⭐ GIVE CLAIM POINTS USING USER ID
    add_points(db, current_user.id, claim_points)

    return {"status": "claimed", "ticket_id": bet.ticket_id}

# ======================================================
# 🧮 CALCULATE POTENTIAL PAYOUT (GET)
# ======================================================
@router.get("/calculate-payout")
def calculate_payout(
    campaign_id: int,
    side: str,
    stake: float,
    db: Session = Depends(get_db),
):
    # -----------------------------------------------
    # 🔍 Fetch campaign by ID
    # -----------------------------------------------
    campaign = db.query(Campaign).filter_by(id=campaign_id).first()
    if not campaign:
        raise HTTPException(404, "Campaign not found")

    # Normalize side input
    side_bool = True if str(side).lower() in ["1", "true", "yes"] else False

    # Get all bets for this campaign
    bets = db.query(Bet).filter_by(campaign_address=campaign.campaign_address).all()

    # -----------------------------------------------
    # 🟢 CASE 1: NO BETS YET — First bettor
    # -----------------------------------------------
    if len(bets) == 0:
        potential_payout = stake * 2     # neutral 1:1 odds
        return {
            "campaign_id": campaign_id,
            "side": side_bool,
            "stake": stake,
            "yes_pool_before": 0,
            "no_pool_before": 0,
            "updated_yes_pool": stake if side_bool else 0,
            "updated_no_pool": stake if not side_bool else 0,
            "total_pool_before": 0,
            "potential_payout": round(potential_payout, 6),
            "potential_profit": round(potential_payout - stake, 6),
            "note": "first_bet",
        }

    # -----------------------------------------------
    # 🟡 CASE 2: Existing bets — normal odds
    # -----------------------------------------------
    yes_pot = sum(float(b.stake) for b in bets if b.side is True)
    no_pot  = sum(float(b.stake) for b in bets if b.side is False)

    total_pool = yes_pot + no_pot
    current_side_pool = yes_pot if side_bool else no_pot

    updated_side_pool = current_side_pool + stake
    updated_total_pool = total_pool + stake

    # Standard parimutuel payout formula
    potential_payout = (stake / updated_side_pool) * updated_total_pool
    potential_profit = potential_payout - stake

    return {
        "campaign_id": campaign_id,
        "side": side_bool,
        "stake": stake,
        "yes_pool_before": yes_pot,
        "no_pool_before": no_pot,
        "updated_yes_pool": updated_side_pool if side_bool else yes_pot,
        "updated_no_pool": updated_side_pool if not side_bool else no_pot,
        "total_pool_before": total_pool,
        "potential_payout": round(potential_payout, 6),
        "potential_profit": round(potential_profit, 6),
    }




# ======================================================
# 🧾 USER BETS
# ======================================================
@router.get("/me/user-bets")
def get_user_bets(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    bets = db.query(Bet).filter(
        Bet.user_wallet == current_user.wallet_address
    ).all()

    return {
        "wallet": current_user.wallet_address,
        "bets": bets,
    }


# ======================================================
# 🏗️ CREATED CAMPAIGNS
# ======================================================
@router.get("/me/created-bets")
def get_created_bets(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    campaigns = db.query(Campaign).filter(
        Campaign.creator_wallet == current_user.wallet_address
    ).all()

    return {
        "wallet": current_user.wallet_address,
        "campaigns": campaigns,
    }


# ======================================================
# 📊 USER SUMMARY
# ======================================================
@router.get("/me/user-summary")
def get_user_summary(
    current_user: User = Depends(get_current_user),
    db: Session = Depends(get_db),
):
    bets = db.query(Bet).filter(
        Bet.user_wallet == current_user.wallet_address
    ).all()

    total_staked = sum(float(b.stake or 0) for b in bets)
    total_claimed = sum(float(b.payout or 0) for b in bets if b.claimed)
    total_profit = total_claimed - total_staked

    return {
        "wallet": current_user.wallet_address,
        "total_staked": round(total_staked, 6),
        "total_claimed": round(total_claimed, 6),
        "total_profit": round(total_profit, 6),
        "bets_count": len(bets),
    }