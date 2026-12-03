from __future__ import annotations

import json
import logging

from app.core.config import get_settings
from app.core.crypto import (
    canonicalize_jcs,
    compute_call_signature,
    derive_ed25519_public_key_bytes,
    generate_agent_api_key,
    hash_password,
    sign_ed25519_jcs,
    verify_ed25519_jcs,
    verify_password,
)
from app.core.logging import SecretRedactionFilter, StructuredJsonFormatter


def test_jcs_canonicalization_and_call_signature_key_order_invariance() -> None:
    sig_a = compute_call_signature(
        "update_contact",
        {"phone": "+92-21-555-0102", "contact_id": "C-102", "nested": {"z": 1.0, "a": -0.0}},
    )
    sig_b = compute_call_signature(
        "update_contact",
        {"contact_id": "C-102", "nested": {"a": 0, "z": 1}, "phone": "+92-21-555-0102"},
    )
    assert sig_a == sig_b
    assert len(sig_a) == 64
    assert canonicalize_jcs({"b": 2, "a": 1}) == b'{"a":1,"b":2}'


def test_ed25519_policy_snapshot_sign_and_tamper_detection() -> None:
    priv_hex = get_settings().policy_signing_private_key_hex
    pub_bytes = derive_ed25519_public_key_bytes(priv_hex)
    snapshot = {"version": 1, "fail_mode": "closed", "rules": {"max_tool_calls": {"limit": 50}}}

    signature = sign_ed25519_jcs(snapshot, priv_hex)
    assert verify_ed25519_jcs(snapshot, signature, pub_bytes) is True

    tampered = {"version": 1, "fail_mode": "open", "rules": {"max_tool_calls": {"limit": 50}}}
    assert verify_ed25519_jcs(tampered, signature, pub_bytes) is False


def test_argon2id_password_and_api_key_entropy() -> None:
    pw_hash = hash_password("CorrectHorseBatteryStaple!99")
    assert pw_hash.startswith("$argon2id$")
    valid, _ = verify_password("CorrectHorseBatteryStaple!99", pw_hash)
    invalid, _ = verify_password("WrongPassword", pw_hash)
    missing_user, _ = verify_password("CorrectHorseBatteryStaple!99", None)
    assert valid is True
    assert invalid is False
    assert missing_user is False

    full_key, prefix, key_hash = generate_agent_api_key()
    assert full_key.startswith("as_")
    assert len(full_key) == 46
    assert len(prefix) == 8
    assert full_key.startswith(prefix)
    assert len(key_hash) == 64


def test_log_filter_masks_api_keys_and_bearer_tokens() -> None:
    filt = SecretRedactionFilter()
    formatter = StructuredJsonFormatter()

    record = logging.LogRecord(
        name="test",
        level=logging.INFO,
        pathname=__file__,
        lineno=10,
        msg="Failed auth for key as_9kQ2x7L1AbCdEfGhIjKlMnOpQrStUvWxYz and Authorization: Bearer super_secret_jwt_123",
        args=(),
        exc_info=None,
    )
    record.structured = {"api_key": "as_secret1234567890", "safe_field": "kept"}  # type: ignore[attr-defined]
    assert filt.filter(record) is True
    rendered = json.loads(formatter.format(record))

    assert "as_9kQ2x7L1" not in rendered["message"]
    assert "super_secret_jwt_123" not in rendered["message"]
    assert rendered["api_key"] == "[REDACTED]"
    assert rendered["safe_field"] == "kept"
