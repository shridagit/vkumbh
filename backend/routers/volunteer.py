import json
from datetime import datetime, timezone
from urllib.parse import quote

from fastapi import APIRouter, Depends, HTTPException
from pydantic import BaseModel, EmailStr, field_validator
from sqlalchemy.orm import Session

from database import SessionLocal
from models.volunteer_registration import VolunteerRegistration
from services.whatsapp_providers import build_confirmation_text, send_whatsapp_confirmation

router = APIRouter()


class VolunteerRegistrationRequest(BaseModel):
    full_name: str
    email: EmailStr
    phone: str

    @field_validator("full_name")
    @classmethod
    def validate_name(cls, value: str) -> str:
        clean_value = value.strip()
        if not clean_value:
            raise ValueError("Full name is required")
        return clean_value

    @field_validator("phone")
    @classmethod
    def validate_phone(cls, value: str) -> str:
        digits_only = "".join(ch for ch in value if ch.isdigit())
        if len(digits_only) != 10:
            raise ValueError("Phone must be a 10-digit number")
        return digits_only


class VolunteerRegistrationResponse(BaseModel):
    reference_id: str
    qr_value: str
    whatsapp_url: str
    whatsapp_status: str
    whatsapp_detail: str | None = None


def get_db():
    db = SessionLocal()
    try:
        yield db
    finally:
        db.close()


@router.post("/register", response_model=VolunteerRegistrationResponse)
def register_volunteer(payload: VolunteerRegistrationRequest, db: Session = Depends(get_db)):
    reference_id = f"VK-{int(datetime.now(timezone.utc).timestamp() * 1000) % 100000000:08d}"
    qr_payload = {
        "referenceId": reference_id,
        "name": payload.full_name,
        "phone": payload.phone,
        "email": payload.email,
        "createdAt": datetime.now(timezone.utc).isoformat(),
    }
    qr_value = json.dumps(qr_payload, separators=(",", ":"))

    plain_message = build_confirmation_text(payload.full_name, reference_id)
    url_message = quote(plain_message)
    whatsapp_url = f"https://wa.me/91{payload.phone}?text={url_message}"

    existing = (
        db.query(VolunteerRegistration)
        .filter(
            VolunteerRegistration.email == payload.email,
            VolunteerRegistration.phone == payload.phone,
        )
        .first()
    )
    if existing:
        raise HTTPException(status_code=409, detail="Volunteer already registered with this email and phone.")

    volunteer = VolunteerRegistration(
        reference_id=reference_id,
        full_name=payload.full_name,
        email=str(payload.email),
        phone=payload.phone,
        qr_value=qr_value,
        whatsapp_url=whatsapp_url,
    )
    db.add(volunteer)
    db.commit()

    delivery_status, delivery_detail = send_whatsapp_confirmation(payload.phone, plain_message)

    return VolunteerRegistrationResponse(
        reference_id=reference_id,
        qr_value=qr_value,
        whatsapp_url=whatsapp_url,
        whatsapp_status=delivery_status,
        whatsapp_detail=delivery_detail,
    )
