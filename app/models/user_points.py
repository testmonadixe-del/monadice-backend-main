from sqlalchemy import Column, ForeignKey, Integer, String, Float, DateTime, func
from app.core.database import Base

class UserPoints(Base):
    __tablename__ = "user_points"

    id = Column(Integer, primary_key=True)
    user_id = Column(Integer, ForeignKey("users.id"), unique=True, nullable=False)
    total_points = Column(Float, default=0.0, nullable=False)

    created_at = Column(DateTime(timezone=True), server_default=func.now())
    updated_at = Column(DateTime(timezone=True), onupdate=func.now(), server_default=func.now())