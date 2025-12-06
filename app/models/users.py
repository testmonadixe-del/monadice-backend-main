from sqlalchemy import Column, String, Integer
from app.core.database import Base

class User(Base):
    __tablename__ = "users"

    id = Column(Integer, primary_key=True, index=True)
    wallet_address = Column(String, unique=True, index=True, nullable=False)
    username = Column(String, unique=True, index=True, nullable=True)
    nonce = Column(String, nullable=True)

    # 🔥 NEW FIELDS FOR REFERRAL SYSTEM
    ref_code = Column(String, unique=True, nullable=True, index=True)
    ref_count = Column(Integer, default=0, nullable=False)