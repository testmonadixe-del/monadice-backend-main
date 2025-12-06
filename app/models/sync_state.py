from sqlalchemy import Column, Integer, BigInteger
from app.core.database import Base

class SyncState(Base):
    __tablename__ = "sync_state"

    id = Column(Integer, primary_key=True, index=True)
    last_synced_block = Column(BigInteger, nullable=False, default=0)