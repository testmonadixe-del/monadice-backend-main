from sqlalchemy import (
    Column,
    Integer,
    String,
    Numeric,
    Boolean,
    TIMESTAMP,
    func,
    UniqueConstraint
)
from app.core.database import Base


class Bet(Base):
    __tablename__ = "bets"

    id = Column(Integer, primary_key=True, index=True)

    user_wallet = Column(String, index=True, nullable=False)
    campaign_address = Column(String, index=True, nullable=False)

    ticket_id = Column(Integer, nullable=False)   # no global unique
    side = Column(Boolean, nullable=False)
    stake = Column(Numeric(18, 6), nullable=False)
    payout = Column(Numeric(18, 6), nullable=True)
    claimed = Column(Boolean, default=False)
    tx_hash = Column(String, nullable=False)
    claim_tx_hash = Column(String, nullable=True)

    created_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    __table_args__ = (
        UniqueConstraint(
            "ticket_id",
            "campaign_address",
            name="uq_ticket_per_campaign"
        ),
    )