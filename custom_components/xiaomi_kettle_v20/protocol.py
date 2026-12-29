"""Original MiIO binary protocol framing and AES-128-CBC cryptography."""

from __future__ import annotations

from dataclasses import dataclass
import hashlib
import json
import struct
from typing import Any

from cryptography.hazmat.primitives import padding
from cryptography.hazmat.primitives.ciphers import Cipher, algorithms, modes

from .const import HELLO_PACKET_HEX, TOKEN_LENGTH

MAGIC_NUMBER = 0x2131
HEADER_SIZE = 32
HEADER_STRUCT = struct.Struct("!HHIII16s")


class ProtocolError(Exception):
    """Base exception for MiIO protocol framing and crypto errors."""


class InvalidTokenError(ProtocolError):
    """Raised when the provided token is malformed or fails decryption."""


class ChecksumMismatchError(ProtocolError):
    """Raised when an incoming packet fails MD5 checksum verification."""


class PacketDecodeError(ProtocolError):
    """Raised when an incoming packet cannot be parsed or decrypted."""


@dataclass(slots=True, frozen=True)
class MiioPacket:
    """Decoded representation of a MiIO network packet."""

    length: int
    unknown: int
    device_id: int
    timestamp: int
    checksum: bytes
    payload: dict[str, Any] | None


def validate_token(token: str) -> bytes:
    """Validate a 32-character hex token and return its raw 16-byte form."""
    if not isinstance(token, str):
        raise InvalidTokenError("Token must be a string")
    cleaned = token.strip()
    if len(cleaned) != TOKEN_LENGTH:
        raise InvalidTokenError(
            f"Token must be exactly {TOKEN_LENGTH} hexadecimal characters"
        )
    try:
        return bytes.fromhex(cleaned)
    except ValueError as err:
        raise InvalidTokenError("Token contains non-hexadecimal characters") from err


def mask_token(token: str | None) -> str:
    """Safely mask a token so secrets never leak into logs or diagnostics."""
    if not token:
        return "<empty>"
    if len(token) <= 6:
        return "***"
    return f"{token[:3]}***{token[-3:]}"


def _derive_key_iv(token_bytes: bytes) -> tuple[bytes, bytes]:
    """Derive AES-128-CBC key and IV from a 16-byte device token."""
    key = hashlib.md5(token_bytes).digest()
    iv = hashlib.md5(key + token_bytes).digest()
    return key, iv


def encrypt_payload(token_bytes: bytes, plaintext: bytes) -> bytes:
    """Encrypt JSON payload bytes using PKCS7 padding and AES-128-CBC."""
    key, iv = _derive_key_iv(token_bytes)
    padder = padding.PKCS7(128).padder()
    padded = padder.update(plaintext) + padder.finalize()
    cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
    encryptor = cipher.encryptor()
    return encryptor.update(padded) + encryptor.finalize()


def decrypt_payload(token_bytes: bytes, ciphertext: bytes) -> bytes:
    """Decrypt AES-128-CBC payload bytes and strip PKCS7 padding."""
    if not ciphertext:
        return b""
    if len(ciphertext) % 16 != 0:
        raise PacketDecodeError("Encrypted payload length is not a multiple of 16")
    key, iv = _derive_key_iv(token_bytes)
    cipher = Cipher(algorithms.AES(key), modes.CBC(iv))
    decryptor = cipher.decryptor()
    try:
        padded = decryptor.update(ciphertext) + decryptor.finalize()
        unpadder = padding.PKCS7(128).unpadder()
        return unpadder.update(padded) + unpadder.finalize()
    except ValueError as err:
        raise InvalidTokenError(
            "Failed to decrypt payload; token may be incorrect"
        ) from err


def build_hello_packet() -> bytes:
    """Build the standard 32-byte MiIO discovery/handshake packet."""
    return bytes.fromhex(HELLO_PACKET_HEX)


def encode_packet(
    token_bytes: bytes,
    device_id: int,
    timestamp: int,
    payload: dict[str, Any],
) -> bytes:
    """Serialize, encrypt, and sign an outgoing MiIO JSON-RPC packet."""
    json_bytes = json.dumps(payload, separators=(",", ":"), ensure_ascii=False).encode(
        "utf-8"
    )
    encrypted = encrypt_payload(token_bytes, json_bytes)
    total_length = HEADER_SIZE + len(encrypted)
    if total_length > 0xFFFF:
        raise ProtocolError(f"Packet size {total_length} exceeds 65535 bytes")

    header_with_token = HEADER_STRUCT.pack(
        MAGIC_NUMBER,
        total_length,
        0x00000000,
        device_id,
        timestamp,
        token_bytes,
    )
    checksum = hashlib.md5(header_with_token + encrypted).digest()
    final_header = HEADER_STRUCT.pack(
        MAGIC_NUMBER,
        total_length,
        0x00000000,
        device_id,
        timestamp,
        checksum,
    )
    return final_header + encrypted


def decode_packet(
    raw_data: bytes,
    token_bytes: bytes | None = None,
    is_hello_response: bool = False,
) -> MiioPacket:
    """Parse and verify an incoming MiIO UDP packet."""
    if len(raw_data) < HEADER_SIZE:
        raise PacketDecodeError(
            f"Packet too short: expected >= {HEADER_SIZE} bytes, got {len(raw_data)}"
        )

    magic, length, unknown, device_id, timestamp, checksum = HEADER_STRUCT.unpack_from(
        raw_data, 0
    )

    if magic != MAGIC_NUMBER:
        raise PacketDecodeError(f"Invalid MiIO magic header: 0x{magic:04x}")

    if length != len(raw_data):
        raise PacketDecodeError(
            f"Packet length mismatch: header={length}, actual={len(raw_data)}"
        )

    encrypted_body = raw_data[HEADER_SIZE:]

    if is_hello_response or not encrypted_body:
        return MiioPacket(
            length=length,
            unknown=unknown,
            device_id=device_id,
            timestamp=timestamp,
            checksum=checksum,
            payload=None,
        )

    if token_bytes is None:
        raise InvalidTokenError("Token is required to decrypt non-hello packets")

    verify_header = HEADER_STRUCT.pack(
        magic,
        length,
        unknown,
        device_id,
        timestamp,
        token_bytes,
    )
    expected_checksum = hashlib.md5(verify_header + encrypted_body).digest()
    if checksum != expected_checksum:
        raise ChecksumMismatchError("Incoming packet MD5 checksum verification failed")

    decrypted = decrypt_payload(token_bytes, encrypted_body)
    cleaned_json = decrypted.rstrip(b"\x00").decode("utf-8", errors="strict")

    try:
        parsed_payload = json.loads(cleaned_json)
    except json.JSONDecodeError as err:
        raise PacketDecodeError("Decrypted payload is not valid JSON") from err

    if not isinstance(parsed_payload, dict):
        raise PacketDecodeError("Decrypted JSON root is not an object")

    return MiioPacket(
        length=length,
        unknown=unknown,
        device_id=device_id,
        timestamp=timestamp,
        checksum=checksum,
        payload=parsed_payload,
    )
