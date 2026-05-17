from sqlalchemy import Column, String, Integer, DateTime, JSON
from datetime import datetime
from database import Base


class Watch(Base):
    __tablename__ = "watches"

    id = Column(String, primary_key=True)
    email = Column(String, nullable=False, index=True)
    restaurant_name = Column(String, nullable=False)
    url = Column(String, nullable=False)
    url_type = Column(String)          # 'resy' or 'opentable'
    venue_id = Column(String)
    image_url = Column(String)
    party_size = Column(Integer, nullable=False)
    dates = Column(JSON, nullable=False)   # [{date, time_start, time_end}, ...]
    status = Column(String, default="pending")  # pending | active | found | expired | error
    created_at = Column(DateTime, default=datetime.utcnow)
    last_checked = Column(DateTime)
    found_slots = Column(JSON)

    def to_dict(self):
        return {
            "id": self.id,
            "email": self.email,
            "restaurant_name": self.restaurant_name,
            "url": self.url,
            "url_type": self.url_type,
            "image_url": self.image_url,
            "party_size": self.party_size,
            "dates": self.dates,
            "status": self.status,
            "created_at": self.created_at.isoformat() if self.created_at else None,
            "last_checked": self.last_checked.isoformat() if self.last_checked else None,
            "found_slots": self.found_slots,
        }
