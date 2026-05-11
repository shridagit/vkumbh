"""Append-only JSON file persistence for volunteer registrations (dev / simple deployments)."""

from __future__ import annotations

import fcntl
import hashlib
import json
import secrets
from pathlib import Path
from typing import Any, Callable

_DATA_DIR = Path(__file__).resolve().parent.parent / "data"
VOLUNTEERS_JSON = _DATA_DIR / "volunteers.json"
UPLOADS_DIR = _DATA_DIR / "volunteer_uploads"


def _ensure_json_file() -> None:
    _DATA_DIR.mkdir(parents=True, exist_ok=True)
    if not VOLUNTEERS_JSON.exists():
        VOLUNTEERS_JSON.write_text("[]", encoding="utf-8")


def read_volunteers() -> list[dict[str, Any]]:
    _ensure_json_file()
    with open(VOLUNTEERS_JSON, encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_SH)
        try:
            raw = handle.read()
            return json.loads(raw) if raw.strip() else []
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def append_volunteer(record: dict[str, Any]) -> None:
    _ensure_json_file()

    def mutator(rows: list[dict[str, Any]]) -> None:
        rows.append(record)

    _mutate_json(mutator)


def email_registered(email: str) -> bool:
    target = email.strip().lower()
    for row in read_volunteers():
        if str(row.get("email", "")).strip().lower() == target:
            return True
    return False


def find_by_email(email: str) -> dict[str, Any] | None:
    target = email.strip().lower()
    for row in read_volunteers():
        if str(row.get("email", "")).strip().lower() == target:
            return row
    return None


def _mutate_json(mutator: Callable[[list[dict[str, Any]]], None]) -> None:
    with open(VOLUNTEERS_JSON, "r+", encoding="utf-8") as handle:
        fcntl.flock(handle.fileno(), fcntl.LOCK_EX)
        try:
            raw = handle.read()
            data: list[dict[str, Any]] = json.loads(raw) if raw.strip() else []
            mutator(data)
            handle.seek(0)
            handle.truncate()
            json.dump(data, handle, indent=2)
        finally:
            fcntl.flock(handle.fileno(), fcntl.LOCK_UN)


def hash_password(password: str) -> str:
    salt = secrets.token_hex(16)
    dk = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("ascii"), 200_000
    )
    return f"{salt}${dk.hex()}"


def verify_password(password: str, stored: str) -> bool:
    try:
        salt, hexhash = stored.split("$", 1)
    except ValueError:
        return False
    dk = hashlib.pbkdf2_hmac(
        "sha256", password.encode("utf-8"), salt.encode("ascii"), 200_000
    )
    return secrets.compare_digest(dk.hex(), hexhash)


def uploads_base_dir() -> Path:
    UPLOADS_DIR.mkdir(parents=True, exist_ok=True)
    return UPLOADS_DIR
