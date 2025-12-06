from fastapi import APIRouter, HTTPException
from web3 import Web3
from app.services.blockchain_service import get_web3
import os, json

router = APIRouter(prefix="/oracle", tags=["Oracle"])

# === CONFIG ===
CHAIN_ID = int(os.getenv("CHAIN_ID", "84532"))
ORACLE_PRIVATE_KEY = os.getenv("ORACLE_PRIVATE_KEY")
if not ORACLE_PRIVATE_KEY:
    raise RuntimeError("❌ ORACLE_PRIVATE_KEY missing in .env")

# === WEB3 SETUP ===
w3 = get_web3()
oracle = w3.eth.account.from_key(ORACLE_PRIVATE_KEY)
oracle_address = oracle.address
print(f"✅ Oracle wallet loaded: {oracle_address}")

# === LOAD ABI ===
with open("app/contracts/BetCampaign.json", "r") as f:
    BET_CAMPAIGN_ABI = json.load(f)


@router.post("/resolve_bet")
def resolve_bet(bet_campaign_address: str, outcome: bool):
    """
    Resolves a BetCampaign by calling contract.resolve(outcome)
    using the backend Oracle wallet on Base Sepolia.
    """
    try:
        # 🧩 Prepare contract
        bet_address = Web3.to_checksum_address(bet_campaign_address)
        contract = w3.eth.contract(address=bet_address, abi=BET_CAMPAIGN_ABI)

        # 🧠 Verify Oracle authorization
        onchain_oracle = contract.functions.oracle().call()
        if onchain_oracle.lower() != oracle_address.lower():
            raise HTTPException(
                status_code=403,
                detail=f"Unauthorized: on-chain oracle is {onchain_oracle}, backend is {oracle_address}"
            )

        print(f"⚙️ Resolving campaign {bet_address} with outcome={outcome}")

        # 🧾 Build TX for resolve(bool)
        tx = contract.functions.resolve(outcome).build_transaction({
            "from": oracle_address,
            "chainId": CHAIN_ID,
            "nonce": w3.eth.get_transaction_count(oracle_address),
            "gas": 300000,
            "gasPrice": w3.eth.gas_price,
        })

        # ✍️ Sign + send
        signed_tx = w3.eth.account.sign_transaction(tx, ORACLE_PRIVATE_KEY)
        tx_hash = w3.eth.send_raw_transaction(signed_tx.raw_transaction)

        print(f"✅ Bet resolved successfully. Tx: {w3.to_hex(tx_hash)}")

        return {
            "status": "success",
            "tx_hash": w3.to_hex(tx_hash),
            "oracle_address": oracle_address,
            "campaign_address": bet_address,
            "outcome": outcome,
        }

    except Exception as e:
        print("❌ Error resolving bet:", e)
        raise HTTPException(status_code=500, detail=str(e))