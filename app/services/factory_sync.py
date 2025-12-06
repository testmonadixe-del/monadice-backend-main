from app.services.blockchain_service import get_web3, get_factory_contract
from app.models.campaign import Campaign, CampaignState
from sqlalchemy.orm import Session
from sqlalchemy import text
from web3 import Web3
import json, os


def sync_campaigns_from_factory(db: Session):

    w3 = get_web3()

    # 🔍 DEBUG: Show which RPC endpoint is being used
    try:
        print(f"🔗 Using RPC: {w3.provider.endpoint_uri}")
    except:
        print("🔗 Using RPC: <unknown provider>")
    factory = get_factory_contract()

    # 1 — Load last synced block
    row = db.execute(text(
        "SELECT last_synced_block FROM sync_state WHERE id = 1"
    )).fetchone()

    last_synced = row[0] if row else 0
    latest_block = w3.eth.block_number

    print(f"\n🔍 Looking for NEW events after block {last_synced}")

    # 2 — batch setup
    BATCH_SIZE = 1000   # safe on Ankr RPC
    MIN_BATCH = 250
    start = last_synced + 1

    while start <= latest_block:

        end = min(start + BATCH_SIZE - 1, latest_block)
        print(f"➡️ Fetching {start} → {end} (batch={BATCH_SIZE})")

        try:
            events = factory.events.CampaignDeployed.get_logs(
                from_block=start,
                to_block=end
            )
        except Exception as e:
            print(f"❌ Error: {e}")
            if BATCH_SIZE > MIN_BATCH:
                BATCH_SIZE //= 2
                print(f"⚠️ Reducing batch → {BATCH_SIZE}")
                continue
            print(f"‼️ Skipping block window {start}-{end}")
            start = end + 1
            continue

        # If we found ANY event → process and STOP completely
        if len(events) > 0:
            print(f"🎯 NEW event found! Count={len(events)}")

            for ev in events:
                args = ev["args"]
                camp_id = int(args["id"])

                # skip if exists
                if db.query(Campaign).filter_by(id=camp_id).first():
                    continue

                db.add(Campaign(
                    id=camp_id,
                    campaign_address=Web3.to_checksum_address(args["campaignAddress"]),
                    creator_wallet=Web3.to_checksum_address(args["creator"]),
                    name="Unknown",
                    symbol="N/A",
                    end_time=int(args["endTime"]),
                    fee_bps=int(args["feeBps"]),
                    creation_stake=float(args["creationStake"]) / 1e6,
                    tx_hash=ev["transactionHash"].hex(),
                    state=CampaignState.open
                ))

                print(f"   ➕ Inserted Campaign ID={camp_id}")

            db.commit()

            # update synced block and STOP
            db.execute(
                text("UPDATE sync_state SET last_synced_block = :b WHERE id = 1"),
                {"b": end}
            )
            db.commit()

            print(f"✅ Sync finished (new event found).")
            return

        # if no events found in this batch → usually means "nothing to sync"
        print("📌 No events in this batch. Stopping early.")
        
        # update synced block and STOP
        db.execute(
            text("UPDATE sync_state SET last_synced_block = :b WHERE id = 1"),
            {"b": end}
        )
        db.commit()

        return

    print("⛔ Reached latest block, no new events.")