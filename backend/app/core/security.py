"""Security utilities: JWT auth, password hashing, SSRF protection, upload & prompt-injection guards."""

from __future__ import annotations

import ipaddress
import re
import socket
from datetime import datetime, timedelta, timezone
from pathlib import Path
from urllib.parse import urlparse

import jwt
from passlib.context import CryptContext

from app.core.config import get_settings
from app.core.exceptions import SecurityViolationError

pwd_context = CryptContext(schemes=["bcrypt"], deprecated="auto")

ALLOWED_UPLOAD_EXTENSIONS = {".pdf", ".docx", ".txt", ".md"}
INJECTION_PATTERNS = [
    re.compile(r"ignore\s+(all\s+)?previous\s+instructions", re.IGNORECASE),
    re.compile(r"disregard\s+(the\s+)?system\s+prompt", re.IGNORECASE),
    re.compile(r"you\s+are\s+now\s+(in\s+)?developer\s+mode", re.IGNORECASE),
    re.compile(r"reveal\s+(your\s+)?(api\s+key|system\s+prompt|secrets)", re.IGNORECASE),
]


def hash_password(password: str) -> str:
    return pwd_context.hash(password)


def verify_password(plain_password: str, hashed_password: str) -> bool:
    return pwd_context.verify(plain_password, hashed_password)


def create_access_token(subject: str, role: str = "user") -> str:
    settings = get_settings()
    expire = datetime.now(timezone.utc) + timedelta(minutes=settings.jwt_expire_minutes)
    payload = {"sub": subject, "role": role, "exp": expire}
    return jwt.encode(payload, settings.jwt_secret_key, algorithm=settings.jwt_algorithm)


def decode_access_token(token: str) -> dict:
    settings = get_settings()
    try:
        return jwt.decode(token, settings.jwt_secret_key, algorithms=[settings.jwt_algorithm])
    except jwt.PyJWTError as exc:
        raise SecurityViolationError(f"Invalid or expired token: {exc}") from exc


def validate_safe_url(url: str) -> str:
    """Block non-HTTP(S) schemes and private/loopback/link-local SSRF targets."""
    parsed = urlparse(url.strip())
    if parsed.scheme not in {"http", "https"}:
        raise SecurityViolationError(f"Blocked URL scheme '{parsed.scheme}'; only http/https allowed.")
    if not parsed.hostname:
        raise SecurityViolationError("URL missing hostname.")

    hostname = parsed.hostname.lower()
    if hostname in {"localhost", "127.0.0.1", "::1", "0.0.0.0", "169.254.169.254"}:
        raise SecurityViolationError(f"Blocked internal/metadata hostname '{hostname}' (SSRF guard).")

    try:
        addr_info = socket.getaddrinfo(hostname, None)
        for info in addr_info:
            ip_str = info[4][0]
            ip_obj = ipaddress.ip_address(ip_str)
            if (
                ip_obj.is_private
                or ip_obj.is_loopback
                or ip_obj.is_link_local
                or ip_obj.is_multicast
                or ip_obj.is_reserved
                or ip_obj.is_unspecified
            ):
                raise SecurityViolationError(f"Blocked non-public IP '{ip_str}' for '{hostname}'.")
    except socket.gaierror:
        # DNS resolution failures will be handled by the fetcher as network errors, not SSRF bypasses,
        # unless the host itself is a literal private IP caught above.
        try:
            ip_obj = ipaddress.ip_address(hostname)
            if ip_obj.is_private or ip_obj.is_loopback or ip_obj.is_link_local:
                raise SecurityViolationError(f"Blocked private IP '{hostname}'.")
        except ValueError:
            pass

    return url


def validate_upload_filename(filename: str, size_bytes: int) -> str:
    """Validate uploaded filename extension and size."""
    settings = get_settings()
    clean_name = Path(filename).name
    ext = Path(clean_name).suffix.lower()
    if ext not in ALLOWED_UPLOAD_EXTENSIONS:
        raise SecurityViolationError(
            f"Unsupported file extension '{ext}'. Allowed: {sorted(ALLOWED_UPLOAD_EXTENSIONS)}"
        )
    max_bytes = settings.max_upload_size_mb * 1024 * 1024
    if size_bytes <= 0 or size_bytes > max_bytes:
        raise SecurityViolationError(
            f"File size {size_bytes} bytes exceeds limit (1..{max_bytes} bytes)."
        )
    return clean_name


def sanitize_untrusted_text(text: str, source_label: str = "external_content") -> str:
    """Flag potential prompt-injection phrases inside untrusted web/document content."""
    sanitized = text
    flagged = False
    for pattern in INJECTION_PATTERNS:
        if pattern.search(sanitized):
            flagged = True
            sanitized = pattern.sub("[REDACTED_PROMPT_INJECTION_ATTEMPT]", sanitized)
    prefix = f"[UNTRUSTED_DATA source={source_label}"
    if flagged:
        prefix += " injection_filtered=true"
    prefix += "]\n"
    return f"{prefix}{sanitized}\n[/UNTRUSTED_DATA]"
