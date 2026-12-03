from __future__ import annotations

import base64
import hashlib
import hmac
import json
import math
import secrets
import string
from decimal import Decimal
from typing import Any

from argon2 import PasswordHasher
from argon2.exceptions import InvalidHashError, VerificationError, VerifyMismatchError
from cryptography.exceptions import InvalidSignature
from cryptography.hazmat.primitives.asymmetric.ed25519 import Ed25519PrivateKey, Ed25519PublicKey

_BASE62_ALPHABET = string.digits + string.ascii_uppercase + string.ascii_lowercase

# OWASP-aligned Argon2id parameters (RFC 9106 second recommended profile)
_PASSWORD_HASHER = PasswordHasher(
    time_cost=3,
    memory_cost=65536,
    parallelism=4,
    hash_len=32,
    salt_len=16,
)

# Dummy Argon2id hash evaluated when username does not exist to prevent timing enumeration
_DUMMY_PASSWORD_HASH = _PASSWORD_HASHER.hash("agentshield_constant_time_dummy_secret")


def hash_password(password: str) -> str:
    return _PASSWORD_HASHER.hash(password)


def verify_password(password: str, password_hash: str | None) -> tuple[bool, bool]:
    """Verify password against Argon2id hash in constant-ish time even when user is absent.

    Returns (is_valid, needs_rehash).
    """
    target_hash = password_hash if password_hash is not None else _DUMMY_PASSWORD_HASH
    try:
        matched = _PASSWORD_HASHER.verify(target_hash, password)
        if password_hash is None:
            return (False, False)
        return (matched, _PASSWORD_HASHER.check_needs_rehash(password_hash))
    except (VerifyMismatchError, VerificationError, InvalidHashError):
        return (False, False)


def sha256_hex(value: str | bytes) -> str:
    raw = value.encode("utf-8") if isinstance(value, str) else value
    return hashlib.sha256(raw).hexdigest()


def constant_time_equals(left: str, right: str) -> bool:
    return hmac.compare_digest(left.encode("utf-8"), right.encode("utf-8"))


def _encode_base62(data: bytes) -> str:
    num = int.from_bytes(data, "big")
    if num == 0:
        return _BASE62_ALPHABET[0]
    chars: list[str] = []
    while num > 0:
        num, rem = divmod(num, 62)
        chars.append(_BASE62_ALPHABET[rem])
    return "".join(reversed(chars))


def generate_agent_api_key() -> tuple[str, str, str]:
    """Generate a 256-bit OS CSPRNG API key prefixed with 'as_'.

    Returns (full_key, key_prefix_8_chars, sha256_hex_hash).
    """
    entropy = secrets.token_bytes(32)  # 256 bits
    encoded = _encode_base62(entropy).rjust(43, "0")
    full_key = f"as_{encoded}"
    prefix = full_key[:8]
    return (full_key, prefix, sha256_hex(full_key))


def generate_opaque_token() -> tuple[str, str]:
    """Generate a 256-bit random URL-safe token and its SHA-256 hex digest."""
    raw = secrets.token_urlsafe(32)
    return (raw, sha256_hex(raw))


def _jcs_normalize(value: Any) -> Any:
    if value is None or isinstance(value, (bool, str)):
        return value
    if isinstance(value, int):
        return value
    if isinstance(value, Decimal):
        if not value.is_finite():
            raise ValueError("Non-finite Decimal values are not valid in RFC 8785 canonical JSON.")
        as_float = float(value)
        if as_float == 0.0:
            return 0
        if as_float.is_integer() and abs(as_float) < (2**53):
            return int(as_float)
        return as_float
    if isinstance(value, float):
        if not math.isfinite(value):
            raise ValueError("NaN and Infinity are forbidden in RFC 8785 canonical JSON.")
        if value == 0.0:
            return 0
        if value.is_integer() and abs(value) < (2**53):
            return int(value)
        return value
    if isinstance(value, (list, tuple)):
        return [_jcs_normalize(item) for item in value]
    if isinstance(value, dict):
        # RFC 8785 §3.2.3: sort object properties lexicographically by UTF-16 code units
        sorted_items = sorted(
            ((str(k), _jcs_normalize(v)) for k, v in value.items()),
            key=lambda kv: kv[0].encode("utf-16-be"),
        )
        return dict(sorted_items)
    raise TypeError(f"Unsupported type for RFC 8785 canonicalization: {type(value)!r}")


def canonicalize_jcs(data: Any) -> bytes:
    """Serialize data according to RFC 8785 JSON Canonicalization Scheme (JCS)."""
    normalized = _jcs_normalize(data)
    serialized = json.dumps(
        normalized,
        ensure_ascii=False,
        allow_nan=False,
        separators=(",", ":"),
    )
    return serialized.encode("utf-8")


def compute_call_signature(tool_name: str, arguments: Any) -> str:
    """Compute SHA-256 call signature over tool name and RFC 8785 canonical arguments."""
    canonical_args = canonicalize_jcs(arguments if arguments is not None else {})
    material = tool_name.encode("utf-8") + b"\x00" + canonical_args
    return hashlib.sha256(material).hexdigest()


def sign_ed25519_jcs(payload: dict[str, Any], private_key_hex: str) -> str:
    """Sign an RFC 8785 canonical JSON payload with Ed25519, returning base64 signature."""
    private_key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(private_key_hex))
    canonical_bytes = canonicalize_jcs(payload)
    signature = private_key.sign(canonical_bytes)
    return base64.b64encode(signature).decode("ascii")


def verify_ed25519_jcs(payload: dict[str, Any], signature_b64: str, public_key_bytes: bytes) -> bool:
    try:
        public_key = Ed25519PublicKey.from_public_bytes(public_key_bytes)
        signature = base64.b64decode(signature_b64, validate=True)
        public_key.verify(signature, canonicalize_jcs(payload))
        return True
    except (InvalidSignature, ValueError):
        return False


def derive_ed25519_public_key_bytes(private_key_hex: str) -> bytes:
    private_key = Ed25519PrivateKey.from_private_bytes(bytes.fromhex(private_key_hex))
    return private_key.public_key().public_bytes_raw()
