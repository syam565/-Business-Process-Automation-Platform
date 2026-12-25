"""Credential encryption at rest (Fernet) and secret masking helpers."""
import base64
import hashlib
import json
from typing import Any

from cryptography.fernet import Fernet, InvalidToken

from app.core.config import get_settings

SECRET_KEYS = {
    "password",
    "secret",
    "token",
    "api_key",
    "apikey",
    "private_key",
    "webhook_secret",
    "smtp_password",
    "imap_password",
    "credentials_json",
    "connection_url",
}


def _get_fernet() -> Fernet:
    settings = get_settings()
    digest = hashlib.sha256(settings.SECRET_KEY.encode("utf-8")).digest()
    key = base64.urlsafe_b64encode(digest)
    return Fernet(key)


def encrypt_value(plain_text: str) -> str:
    """Encrypt a sensitive string using Fernet."""
    return _get_fernet().encrypt(plain_text.encode("utf-8")).decode("utf-8")


def decrypt_value(cipher_text: str) -> str:
    """Decrypt a Fernet-encrypted string."""
    try:
        return _get_fernet().decrypt(cipher_text.encode("utf-8")).decode("utf-8")
    except InvalidToken as exc:
        raise ValueError("Unable to decrypt connector credential") from exc


def encrypt_config(config: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of connector config with sensitive values encrypted."""
    encrypted: dict[str, Any] = {}
    for k, v in config.items():
        if k.lower() in SECRET_KEYS and v is not None and v != "":
            serialized = v if isinstance(v, str) else json.dumps(v)
            encrypted[k] = f"enc:{encrypt_value(serialized)}"
        else:
            encrypted[k] = v
    return encrypted


def decrypt_config(config: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of connector config with encrypted values decrypted."""
    decrypted: dict[str, Any] = {}
    for k, v in config.items():
        if isinstance(v, str) and v.startswith("enc:"):
            decrypted[k] = decrypt_value(v[4:])
        else:
            decrypted[k] = v
    return decrypted


def mask_config(config: dict[str, Any]) -> dict[str, Any]:
    """Return a copy of connector config with secrets masked for API responses."""
    masked: dict[str, Any] = {}
    for k, v in config.items():
        if k.lower() in SECRET_KEYS or (isinstance(v, str) and v.startswith("enc:")):
            masked[k] = "***" if v else ""
        else:
            masked[k] = v
    return masked
