import base64
import os

import pytest

from app.core.config import Settings
from app.core.exceptions import AuthenticationError, SecurityError
from app.core.logging import redact_secrets
from app.core.security import (
    AESGCMCredentialCipher,
    create_access_token,
    decode_access_token,
    hash_password,
    verify_password,
)


def test_password_hashing_and_verification() -> None:
    hashed = hash_password("CorrectHorseBatteryStaple!99")
    assert hashed != "CorrectHorseBatteryStaple!99"
    assert verify_password("CorrectHorseBatteryStaple!99", hashed) is True
    assert verify_password("WrongPassword", hashed) is False


def test_credential_cipher_encrypt_decrypt_and_aad() -> None:
    key = base64.urlsafe_b64encode(os.urandom(32)).decode("ascii")
    cipher = AESGCMCredentialCipher(key)
    ciphertext, nonce = cipher.encrypt("ssh-ed25519-secret-key", associated_data=b"server-1")

    assert ciphertext != "ssh-ed25519-secret-key"
    assert (
        cipher.decrypt(ciphertext, nonce, associated_data=b"server-1") == "ssh-ed25519-secret-key"
    )

    with pytest.raises(SecurityError):
        cipher.decrypt(ciphertext, nonce, associated_data=b"server-2")


def test_jwt_roundtrip_and_invalid_token() -> None:
    secret = "test-secret-with-plenty-of-entropy-for-hs256"
    token = create_access_token("user-123", secret_key=secret, expires_minutes=5)
    payload = decode_access_token(token, secret_key=secret)
    assert payload["sub"] == "user-123"
    assert payload["type"] == "access"

    with pytest.raises(AuthenticationError):
        decode_access_token(token, secret_key="wrong-secret-with-at-least-32-bytes-length")


def test_secret_redaction_scrubs_keys_and_tokens() -> None:
    raw = (
        "-----BEGIN OPENSSH PRIVATE KEY-----\n"
        "supersecretkeymaterial\n"
        "-----END OPENSSH PRIVATE KEY-----\n"
        "api_key=sk-1234567890abcdef1234 password=hunter2"
    )
    redacted = redact_secrets(raw)
    assert "supersecretkeymaterial" not in redacted
    assert "sk-1234567890abcdef1234" not in redacted
    assert "hunter2" not in redacted


def test_production_settings_reject_placeholder_secrets() -> None:
    settings = Settings(app_env="production")
    with pytest.raises(ValueError):
        settings.validate_production_secrets()
