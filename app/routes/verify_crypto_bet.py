from fastapi import APIRouter, Depends, HTTPException
from sqlalchemy.orm import Session
from datetime import datetime, timezone
from web3 import Web3

from app.core.deps import get_db
from app.models.campaign import Campaign, CampaignState
from app.models.campaign_conditions import CampaignCondition
from app.services.price_service import get_crypto_price_usd
from app.routes.oracle_routes import resolve_bet  # we’ll call this to finalize on-chain

router = APIRouter(prefix="/verify-crypto-bet", tags=["Crypto Bet Verification"])


@router.post("/{campaign_address}")
def verify_crypto_bet(campaign_address: str, db: Session = Depends(get_db)):
    """
    Verifies a crypto bet after its end_time by fetching the real price from CoinGecko.
    Compares with the target_value and resolves the campaign on-chain via the oracle.
    """

    # 🧩 Find campaign + condition
    campaign = db.query(Campaign).filter(Campaign.campaign_address == campaign_address).first()
    condition = db.query(CampaignCondition).filter(CampaignCondition.campaign_address == campaign_address).first()

    if not campaign or not condition:
        raise HTTPException(status_code=404, detail="Campaign or condition not found")

    if condition.category != "crypto":
        raise HTTPException(status_code=400, detail="Not a crypto campaign")

   # ⏰ Ensure campaign has ended (prevent early resolve)
    now_ts = int(datetime.now(timezone.utc).timestamp())
    if now_ts < condition.end_time:
        return {
            "status": "too_early",
            "message": "Campaign end time has not passed yet",
            "now": now_ts,
            "end_time": condition.end_time
        }
    
    # 🪙 Fetch live price
    try:
        symbol = condition.symbol_or_entity.upper()
        current_price = get_crypto_price_usd(symbol)
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to fetch price: {str(e)}")

    # 🧮 Compare with target
    operator = condition.operator.lower()
    target = float(condition.target_value)
    outcome_true = None

    if operator == "greater_than":
        outcome_true = current_price > target
    elif operator == "less_than":
        outcome_true = current_price < target
    else:
        raise HTTPException(status_code=400, detail=f"Unsupported operator: {operator}")

    # ✅ Call Oracle to resolve on-chain
    try:
        result = resolve_bet(
            bet_campaign_address=campaign_address,
            outcome=outcome_true
        )
    except Exception as e:
        raise HTTPException(status_code=500, detail=f"Failed to resolve on-chain: {str(e)}")

    # 🗄️ Update DB
    campaign.state = CampaignState.resolved
    campaign.outcome_true = 1 if outcome_true else 0
    db.commit()

    print(f"✅ Campaign {campaign_address} resolved on-chain. Outcome={outcome_true}")

    return {
        "status": "resolved",
        "symbol": symbol,
        "price_usd": current_price,
        "target_value": target,
        "operator": operator,
        "outcome": outcome_true,
        "tx_hash": result.get("tx_hash"),
        "oracle_address": result.get("oracle_address")
    }