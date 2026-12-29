"""Unit tests for MiIO binary packet framing, checksums, and AES-128-CBC crypto."""

from __future__ import annotations

import pytest

from custom_components.xiaomi_kettle_v20.protocol import (
    HEADER_SIZE,
    ChecksumMismatchError,
    InvalidTokenError,
    PacketDecodeError,
    build_hello_packet,
    decode_packet,
    encode_packet,
    mask_token,
    validate_token,
)


def test_validate_token_valid(sample_token: str) -> None:
    """Verify valid 32-hex token converts to 16 bytes."""
    raw = validate_token(sample_token)
    assert isinstance(raw, bytes)
    assert len(raw) == 16


@pytest.mark.parametrize(
    "bad_token",
    [
        "",
        "1234",
        "z" * 32,
        "0123456789abcdef0123456789abcde",   # 31 chars
        "0123456789abcdef0123456789abcdef0", # 33 chars
    ],
)
def test_validate_token_invalid(bad_token: str) -> None:
    """Reject malformed or wrong-length tokens."""
    with pytest.raises(InvalidTokenError):
        validate_token(bad_token)


def test_mask_token_hides_secrets(sample_token: str) -> None:
    """Ensure token masking never exposes full secret."""
    masked = mask_token(sample_token)
    assert sample_token not in masked
    assert masked == "012***def"
    assert mask_token("") == "<empty>"


def test_hello_packet_roundtrip() -> None:
    """Verify 32-byte hello packet structure."""
    hello = build_hello_packet()
    assert len(hello) == HEADER_SIZE
    decoded = decode_packet(hello, is_hello_response=True)
    assert decoded.length == HEADER_SIZE
    assert decoded.payload is None


def test_encode_decode_encrypted_roundtrip(sample_token: str) -> None:
    """Verify AES-128-CBC encryption, MD5 signing, and decryption."""
    token_bytes = validate_token(sample_token)
    payload = {
        "id": 42,
        "method": "get_properties",
        "params": [{"did": "2.1", "siid": 2, "piid": 1}],
    }
    wire = encode_packet(
        token_bytes=token_bytes,
        device_id=0x12345678,
        timestamp=1700000000,
        payload=payload,
    )
    assert len(wire) > HEADER_SIZE

    decoded = decode_packet(wire, token_bytes=token_bytes, is_hello_response=False)
    assert decoded.device_id == 0x12345678
    assert decoded.timestamp == 1700000000
    assert decoded.payload == payload


def test_checksum_mismatch_detected(sample_token: str) -> None:
    """Corrupting a byte in encrypted body must raise ChecksumMismatchError."""
    token_bytes = validate_token(sample_token)
    wire = bytearray(
        encode_packet(token_bytes, 0x11223344, 100, {"id": 1, "method": "miIO.info"})
    )
    wire[-1] ^= 0xFF
    with pytest.raises(ChecksumMismatchError):
        decode_packet(bytes(wire), token_bytes=token_bytes)


def test_wrong_token_fails_decryption(sample_token: str) -> None:
    """Decrypting with a different token must fail cleanly."""
    good_bytes = validate_token(sample_token)
    wrong_bytes = validate_token("fedcba9876543210fedcba9876543210")
    wire = encode_packet(good_bytes, 0x11223344, 100, {"id": 1, "method": "miIO.info"})
    with pytest.raises((ChecksumMismatchError, InvalidTokenError, PacketDecodeError)):
        decode_packet(wire, token_bytes=wrong_bytes)
