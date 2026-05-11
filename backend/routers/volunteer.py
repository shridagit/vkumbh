import json
from datetime import datetime, timezone
from urllib.parse import quote

from fastapi import APIRouter, File, Form, HTTPException, UploadFile
from pydantic import BaseModel, EmailStr, field_validator

from services.volunteer_json_store import (
    append_volunteer,
    email_registered,
    find_by_email,
    hash_password,
    uploads_base_dir,
    verify_password,
)
from services.whatsapp_providers import build_confirmation_text, send_whatsapp_confirmation

router = APIRouter()

PHONE_PATTERN_LEN = 10
AADHAR_LEN = 12


class VolunteerLoginRequest(BaseModel):
    email: EmailStr
    password: str

    @field_validator("password")
    @classmethod
    def password_non_empty(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("Password is required")
        return value


class VolunteerLoginResponse(BaseModel):
    reference_id: str
    full_name: str
    email: str


def _digits(value: str) -> str:
    return "".join(ch for ch in value if ch.isdigit())


def _build_full_name(first: str, middle: str, last: str) -> str:
    parts = [first.strip(), middle.strip(), last.strip()]
    return " ".join(p for p in parts if p)


@router.post("/login", response_model=VolunteerLoginResponse)
def volunteer_login(payload: VolunteerLoginRequest) -> VolunteerLoginResponse:
    row = find_by_email(str(payload.email))
    if not row:
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    stored_hash = row.get("password_hash")
    if not isinstance(stored_hash, str) or not verify_password(
        payload.password, stored_hash
    ):
        raise HTTPException(status_code=401, detail="Invalid email or password.")

    return VolunteerLoginResponse(
        reference_id=str(row["reference_id"]),
        full_name=str(row.get("full_name", "")),
        email=str(row.get("email", "")),
    )


class VolunteerRegistrationResponse(BaseModel):
    reference_id: str
    qr_value: str
    whatsapp_url: str
    whatsapp_status: str
    whatsapp_detail: str | None = None


@router.post("/register", response_model=VolunteerRegistrationResponse)
async def register_volunteer(
    firstName: str = Form(...),
    middleName: str = Form(""),
    lastName: str = Form(...),
    phone: str = Form(...),
    emergencyPhone: str = Form(...),
    address: str = Form(...),
    qualification: str = Form(...),
    dob: str = Form(...),
    aadharNo: str = Form(...),
    gender: str = Form(...),
    bloodGroup: str = Form(""),
    motherTongue: str = Form(""),
    languagesKnown: str = Form(...),
    enrollmentDate: str = Form(...),
    email: str = Form(...),
    institute: str = Form(""),
    unit: str = Form(""),
    profession: str = Form(""),
    specialSkills: str = Form(""),
    tshirtSize: str = Form(...),
    maritalStatus: str = Form(""),
    phyDisability: str = Form(""),
    chronicDisease: str = Form(""),
    ongoingMedications: str = Form(""),
    password: str = Form(...),
    photo: UploadFile | None = File(None),
    aadhar_copy: UploadFile | None = File(None),
) -> VolunteerRegistrationResponse:
    clean_phone = _digits(phone)
    clean_emergency = _digits(emergencyPhone)
    if len(clean_phone) != PHONE_PATTERN_LEN:
        raise HTTPException(status_code=400, detail="Phone must be a 10-digit number.")
    if len(clean_emergency) != PHONE_PATTERN_LEN:
        raise HTTPException(
            status_code=400, detail="Emergency contact must be a 10-digit number."
        )
    if len(_digits(aadharNo)) != AADHAR_LEN:
        raise HTTPException(status_code=400, detail="Aadhaar must be 12 digits.")
    if len(password) < 6:
        raise HTTPException(
            status_code=400, detail="Password must be at least 6 characters."
        )

    email_clean = email.strip()
    if email_registered(email_clean):
        raise HTTPException(
            status_code=409,
            detail="Volunteer already registered with this email.",
        )

    reference_id = (
        f"VK-{int(datetime.now(timezone.utc).timestamp() * 1000) % 100000000:08d}"
    )
    full_name = _build_full_name(firstName, middleName, lastName)

    upload_root = uploads_base_dir() / reference_id
    upload_root.mkdir(parents=True, exist_ok=True)
    data_dir = upload_root.parent.parent

    photo_path: str | None = None
    if photo and photo.filename:
        ext = _safe_file_suffix(photo.filename)
        dest = upload_root / f"photo{ext}"
        body = await photo.read()
        dest.write_bytes(body)
        photo_path = str(dest.relative_to(data_dir))

    aadhar_path: str | None = None
    if aadhar_copy and aadhar_copy.filename:
        ext = _safe_file_suffix(aadhar_copy.filename)
        dest = upload_root / f"aadhar_copy{ext}"
        body = await aadhar_copy.read()
        dest.write_bytes(body)
        aadhar_path = str(dest.relative_to(data_dir))

    qr_payload = {
        "referenceId": reference_id,
        "name": full_name,
        "phone": clean_phone,
        "email": email_clean,
        "createdAt": datetime.now(timezone.utc).isoformat(),
    }
    qr_value = json.dumps(qr_payload, separators=(",", ":"))

    plain_message = build_confirmation_text(full_name, reference_id)
    url_message = quote(plain_message)
    whatsapp_url = f"https://wa.me/91{clean_phone}?text={url_message}"

    record = {
        "reference_id": reference_id,
        "full_name": full_name,
        "first_name": firstName.strip(),
        "middle_name": middleName.strip(),
        "last_name": lastName.strip(),
        "phone": clean_phone,
        "emergency_phone": clean_emergency,
        "address": address.strip(),
        "qualification": qualification.strip(),
        "dob": dob.strip(),
        "aadhar_no": _digits(aadharNo),
        "gender": gender.strip(),
        "blood_group": bloodGroup.strip(),
        "mother_tongue": motherTongue.strip(),
        "languages_known": languagesKnown.strip(),
        "enrollment_date": enrollmentDate.strip(),
        "email": email_clean,
        "institute": institute.strip(),
        "unit": unit.strip(),
        "profession": profession.strip(),
        "special_skills": specialSkills.strip(),
        "tshirt_size": tshirtSize.strip(),
        "marital_status": maritalStatus.strip(),
        "phy_disability": phyDisability.strip(),
        "chronic_disease": chronicDisease.strip(),
        "ongoing_medications": ongoingMedications.strip(),
        "password_hash": hash_password(password),
        "photo_path": photo_path,
        "aadhar_copy_path": aadhar_path,
        "qr_value": qr_value,
        "whatsapp_url": whatsapp_url,
        "created_at": datetime.now(timezone.utc).isoformat(),
    }

    append_volunteer(record)

    delivery_status, delivery_detail = send_whatsapp_confirmation(
        clean_phone, plain_message
    )

    return VolunteerRegistrationResponse(
        reference_id=reference_id,
        qr_value=qr_value,
        whatsapp_url=whatsapp_url,
        whatsapp_status=delivery_status,
        whatsapp_detail=delivery_detail,
    )


def _safe_file_suffix(filename: str) -> str:
    """Return a safe file extension including the dot, default .bin."""
    name = filename.strip()
    if "." in name:
        ext = "." + name.rsplit(".", 1)[-1].lower()
        if len(ext) <= 8:
            return ext
    return ".bin"
