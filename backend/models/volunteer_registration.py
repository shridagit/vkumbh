from sqlalchemy import Column, DateTime, Integer, String, func

from database import Base


class VolunteerRegistration(Base):
    __tablename__ = "volunteer_registrations"

    id = Column(Integer, primary_key=True, index=True)
    reference_id = Column(String, unique=True, nullable=False, index=True)
    full_name = Column(String, nullable=False)
    email = Column(String, nullable=False, index=True)
    phone = Column(String, nullable=False, index=True)
    qr_value = Column(String, nullable=False)
    whatsapp_url = Column(String, nullable=False)
    created_at = Column(DateTime(timezone=True), server_default=func.now(), nullable=False)
