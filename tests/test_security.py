import hashlib
import hmac

from app.security import verify_signature

SECRET = "s3cret"


def sign(body: bytes) -> str:
    return "sha256=" + hmac.new(SECRET.encode(), body, hashlib.sha256).hexdigest()


def test_accepts_valid_signature():
    assert verify_signature(SECRET, b'{"a":1}', sign(b'{"a":1}'))


def test_rejects_tampered_body():
    assert not verify_signature(SECRET, b'{"a":2}', sign(b'{"a":1}'))


def test_rejects_missing_or_malformed_header():
    assert not verify_signature(SECRET, b"{}", None)
    assert not verify_signature(SECRET, b"{}", "md5=abc")
