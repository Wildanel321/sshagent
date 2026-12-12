import base64
import hashlib
import os
from datetime import UTC, datetime, timedelta
from typing import Any, Protocol
from uuid import uuid4

import jwt
from argon2 import PasswordHasher
from argon2.exceptions import VerifyMismatchError
from cryptography.hazmat.primitives.ciphers.aead import AESGCM

from app.core.exceptions import AuthenticationError, SecurityError

_password_hasher = PasswordHasher()


def hash_password(password: str) -> str:
    return _password_hasher.hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    try:
        return _password_hasher.verify(password_hash, password)
    except VerifyMismatchError:
        return False


def hash_token(raw_token: str) -> str:
    return hashlib.sha256(raw_token.encode("utf-8")).hexdigest()


class CredentialCipher(Protocol):
    """Abstraction allowing local AES-GCM encryption or future external KMS backends."""

    key_version: str

    def encrypt(self, plaintext: str, associated_data: bytes | None = None) -> tuple[str, str]:
        """Return (ciphertext_b64, nonce_b64)."""
        ...

    def decrypt(
        self, ciphertext_b64: str, nonce_b64: str, associated_data: bytes | None = None
    ) -> str:
        """Decrypt and verify integrity."""
        ...


class AESGCMCredentialCipher:
    """AES-256-GCM authenticated encryption for SSH keys, passphrases, and AI API keys."""

    def __init__(self, master_key_b64: str, key_version: str = "v1") -> None:
        try:
            raw_key = base64.urlsafe_b64decode(master_key_b64.encode("ascii"))
        except Exception as exc:
            raise SecurityError("Invalid CREDENTIAL_MASTER_KEY encoding.") from exc
        if len(raw_key) != 32:
            raise SecurityError("CREDENTIAL_MASTER_KEY must decode to exactly 32 bytes.")
        self._aesgcm = AESGCM(raw_key)
        self.key_version = key_version

    def encrypt(self, plaintext: str, associated_data: bytes | None = None) -> tuple[str, str]:
        nonce = os.urandom(12)
        ciphertext = self._aesgcm.encrypt(nonce, plaintext.encode("utf-8"), associated_data)
        return (
            base64.b64encode(ciphertext).decode("ascii"),
            base64.b64encode(nonce).decode("ascii"),
        )

    def decrypt(
        self, ciphertext_b64: str, nonce_b64: str, associated_data: bytes | None = None
    ) -> str:
        try:
            nonce = base64.b64decode(nonce_b64.encode("ascii"))
            ciphertext = base64.b64decode(ciphertext_b64.encode("ascii"))
            plaintext = self._aesgcm.decrypt(nonce, ciphertext, associated_data)
            return plaintext.decode("utf-8")
        except Exception as exc:
            raise SecurityError("Failed to decrypt stored credential.") from exc


def create_access_token(
    subject: str,
    secret_key: str,
    algorithm: str = "HS256",
    expires_minutes: int = 30,
    extra_claims: dict[str, Any] | None = None,
) -> str:
    now = datetime.now(UTC)
    payload: dict[str, Any] = {
        "sub": subject,
        "type": "access",
        "jti": str(uuid4()),
        "iat": int(now.timestamp()),
        "exp": int((now + timedelta(minutes=expires_minutes)).timestamp()),
    }
    if extra_claims:
        payload.update(extra_claims)
    return jwt.encode(payload, secret_key, algorithm=algorithm)


def decode_access_token(
    token: str,
    secret_key: str,
    algorithm: str = "HS256",
) -> dict[str, Any]:
    try:
        payload = jwt.decode(token, secret_key, algorithms=[algorithm])
    except jwt.PyJWTError as exc:
        raise AuthenticationError("Invalid or expired authentication token.") from exc
    if payload.get("type") != "access" or not payload.get("sub"):
        raise AuthenticationError("Malformed authentication token.")
    return payload
