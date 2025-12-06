from sqlalchemy import Column, Integer, String, Float, BigInteger, JSON, UniqueConstraint
from app.core.database import Base

class VerifiedDraft(Base):
    __tablename__ = "verified_drafts"

    id = Column(Integer, primary_key=True, index=True)

    # Wallet of draft creator
    user_wallet = Column(String, nullable=False, index=True)

    # ⭐ NEW: deterministic nonce used to match chain campaign ID
    draft_nonce = Column(Integer, nullable=False)

    # Verification data
    category = Column(String, nullable=False)
    data_source = Column(String, nullable=False)

    symbol_or_entity = Column(String, nullable=True)
    operator = Column(String, nullable=True)
    target_value = Column(Float, nullable=True)
    currency = Column(String, nullable=True)

    end_time = Column(BigInteger, nullable=True)

    raw_text = Column(String, nullable=True)
    parsed_data = Column(JSON, nullable=True)

    __table_args__ = (
        # user_wallet + nonce must be unique together
        UniqueConstraint("user_wallet", "draft_nonce", name="uq_verified_draft_wallet_nonce"),
    )