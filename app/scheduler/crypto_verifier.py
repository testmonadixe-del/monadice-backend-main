import asyncio
from datetime import datetime, timezone
from sqlalchemy.orm import Session
from sqlalchemy import and_

from app.core.database import SessionLocal
from app.models.campaign import Campaign, CampaignState
from app.models.campaign_conditions import CampaignCondition
from app.routes.verify_crypto_bet import verify_crypto_bet


async def crypto_verification_scheduler():
    """
    Auto-verifies expired crypto campaigns every 30 seconds.
    Uses optimized indexes + safe outer join.
    """
    print("🔄 Scheduler started successfully!")
    while True:
        await asyncio.sleep(300)  # run every 30 seconds

        print("Looking for campaigns to resolve: Automatically")
        
        now_ts = int(datetime.now(timezone.utc).timestamp())
        db: Session = SessionLocal()

        try:
            # -------------------------------------------------------
            # 1) FIND expired crypto campaigns efficiently
            # -------------------------------------------------------
            campaigns = (
                db.query(Campaign)
                .join(
                    CampaignCondition,
                    Campaign.campaign_address == CampaignCondition.campaign_address,
                    isouter=True  # ← avoids crash if no condition exists
                )
                .filter(
                    Campaign.state == CampaignState.open,
                    CampaignCondition.category == "crypto",
                    CampaignCondition.end_time < now_ts - 60  # grace period
                )
                .all()
            )

            # -------------------------------------------------------
            # 2) Process each expired campaign
            # -------------------------------------------------------
            for camp in campaigns:
                print(f"[AUTO VERIFY] Campaign expired → {camp.campaign_address}")

                try:
                    verify_crypto_bet(camp.campaign_address, db)
                except Exception as e:
                    print(f"[ERROR] verify_crypto_bet failed for {camp.campaign_address}: {e}")
                    continue

        except Exception as e:
            print("Scheduler Error:", e)

        finally:
            db.close()