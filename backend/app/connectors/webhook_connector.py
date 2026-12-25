"""Webhook connector with SSRF protection, HMAC signatures, timeouts, and retries."""
import hashlib
import hmac
import ipaddress
import socket
import time
from typing import Any
from urllib.parse import urlparse

import httpx

from app.connectors.base import BaseConnector, ConnectorError


def validate_external_url(url: str) -> str:
    """Validate URL scheme and block private/loopback/link-local IPs (SSRF protection)."""
    parsed = urlparse(url)
    if parsed.scheme not in ("http", "https"):
        raise ConnectorError("Only http and https URLs are allowed")
    hostname = parsed.hostname
    if not hostname:
        raise ConnectorError("URL must contain a valid hostname")
    if hostname.lower() in ("localhost", "127.0.0.1", "::1", "0.0.0.0"):
        raise ConnectorError("Access to localhost/loopback addresses is blocked (SSRF protection)")

    try:
        addr_info = socket.getaddrinfo(hostname, None)
    except socket.gaierror as exc:
        raise ConnectorError(f"Unable to resolve host: {hostname}") from exc

    for info in addr_info:
        ip_str = info[4][0]
        ip = ipaddress.ip_address(ip_str)
        if ip.is_private or ip.is_loopback or ip.is_link_local or ip.is_reserved or ip.is_multicast:
            raise ConnectorError(f"Access to private/internal IP {ip_str} is blocked (SSRF protection)")
    return url


def compute_hmac_signature(secret: str, body: bytes) -> str:
    return hmac.new(secret.encode("utf-8"), body, hashlib.sha256).hexdigest()


def verify_hmac_signature(secret: str, body: bytes, signature: str) -> bool:
    expected = compute_hmac_signature(secret, body)
    return hmac.compare_digest(expected, signature)


class WebhookConnector(BaseConnector):
    """Sends outbound HTTP requests with SSRF blocking, timeout, and retry handling."""

    def test_connection(self) -> dict[str, Any]:
        url = self.config.get("url", "")
        validate_external_url(url)
        return {"status": "ok", "connector": "webhook", "url": url}

    def send_request(self, params: dict[str, Any]) -> dict[str, Any]:
        url = params.get("url") or self.config.get("url", "")
        validate_external_url(url)
        method = str(params.get("method", self.config.get("method", "POST"))).upper()
        timeout = float(params.get("timeout", self.config.get("timeout", 10.0)))
        max_retries = min(int(params.get("max_retries", self.config.get("max_retries", 2))), 5)
        payload = params.get("payload") or {}
        headers = dict(params.get("headers") or {})

        last_err: Exception | None = None
        for attempt in range(max_retries + 1):
            try:
                with httpx.Client(timeout=timeout) as client:
                    resp = client.request(method, url, json=payload, headers=headers)
                if resp.status_code >= 500 and attempt < max_retries:
                    time.sleep(0.1 * (2 ** attempt))
                    continue
                return {
                    "status": "ok" if resp.status_code < 400 else "error",
                    "status_code": resp.status_code,
                    "attempts": attempt + 1,
                }
            except Exception as exc:
                last_err = exc
                if attempt < max_retries:
                    time.sleep(0.1 * (2 ** attempt))
                    continue
        raise ConnectorError(f"Webhook request failed after {max_retries + 1} attempts: {last_err}")

    def execute(self, operation: str, params: dict[str, Any]) -> dict[str, Any]:
        if operation == "send":
            return self.send_request(params)
        raise ConnectorError(f"Unsupported Webhook connector operation: {operation}")
