from sqlalchemy import Column, Integer, String, Float, ForeignKey, BigInteger, JSON
from sqlalchemy.orm import relationship
from app.core.database import Base

class CampaignCondition(Base):
    __tablename__ = "campaign_conditions"

    id = Column(Integer, primary_key=True, index=True)

    # Relationship
    campaign_address = Column(String, ForeignKey("campaigns.campaign_address"), nullable=False, unique=True)

    # Universal fields
    category = Column(String, nullable=False)             # 'crypto', 'sports'
    data_source = Column(String, nullable=False)          # 'coingecko', 'api-football'

    # Condition logic
    symbol_or_entity = Column(String, nullable=True)      # 'BTC', 'Barcelona'
    operator = Column(String, nullable=True)              # 'greater_than', 'less_than', 'win'
    target_value = Column(Float, nullable=True)           # 100000.0 or None
    currency = Column(String, nullable=True)              # 'USD'

    # Campaign info
    end_time = Column(BigInteger, nullable=True)
    raw_text = Column(String, nullable=True)              # original user input
    parsed_data = Column(JSON, nullable=True)             # GPT or regex structured result

    # Relationship
    campaign = relationship("Campaign", backref="condition")