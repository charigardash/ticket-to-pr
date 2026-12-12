import hashlib
import hmac


def verify_signature(secret: str, raw_body: bytes, header: str | None) -> bool:
    """Verify GitHub's X-Hub-Signature-256 (HMAC-SHA256 over the raw request body)."""
    if not header or not header.startswith("sha256="):
        return False
    expected = "sha256=" + hmac.new(secret.encode(), raw_body, hashlib.sha256).hexdigest()
    return hmac.compare_digest(expected, header)  # constant-time comparison
