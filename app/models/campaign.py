from sqlalchemy import Column, String, Integer, BigInteger, Numeric, Enum, ForeignKey, TIMESTAMP, func, Boolean
from sqlalchemy.orm import relationship
import enum
from app.core.database import Base


class CampaignState(enum.Enum):
    open = "open"
    resolved = "resolved"
    canceled = "canceled"


class Campaign(Base):
    __tablename__ = "campaigns"

    # IMPORTANT: on-chain ID must be primary key
    id = Column(Integer, primary_key=True, autoincrement=False, index=True)

    # campaign info from factory event
    campaign_address = Column(String, unique=True, index=True, nullable=False)
    creator_wallet = Column(String, ForeignKey("users.wallet_address"), nullable=False)
    name = Column(String, nullable=False)
    symbol = Column(String, nullable=False)

    end_time = Column(BigInteger, nullable=False)
    fee_bps = Column(Integer, nullable=False)
    creation_stake = Column(Numeric(precision=18, scale=6), nullable=False)
    tx_hash = Column(String, nullable=True)

    # status
    state = Column(Enum(CampaignState), nullable=False, default=CampaignState.open)
    outcome_true = Column(Integer, nullable=True)

    creation_points_given = Column(Boolean, default=False)

    banner_url = Column(String, nullable=True)

    # metadata
    deployed_at = Column(TIMESTAMP(timezone=True), server_default=func.now())

    # relationships
    creator = relationship("User", backref="campaigns")