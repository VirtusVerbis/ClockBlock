from __future__ import annotations

import hashlib
import secrets
import string

from ecdsa import SECP256k1, SigningKey, VerifyingKey
from ecdsa.util import sigdecode_string

from server.config import settings

_CHALLENGE_ALPHABET = string.ascii_uppercase + string.digits


def generate_challenge(length: int = 32) -> bytes:
    return "".join(secrets.choice(_CHALLENGE_ALPHABET) for _ in range(length)).encode(
        "ascii"
    )


def _auth_digest(uuid: str, challenge: bytes) -> bytes:
    return hashlib.sha256(
        hashlib.sha256(uuid.encode() + b"\n" + challenge).digest()
    ).digest()


def verify_client_signature(uuid: str, challenge: bytes, signature: bytes) -> bool:
    if len(signature) != 64:
        return False
    try:
        sk = SigningKey.from_string(
            bytes.fromhex(settings.backend_auth_key_hex), curve=SECP256k1
        )
        vk: VerifyingKey = sk.get_verifying_key()
        vk.verify_digest(
            signature, _auth_digest(uuid, challenge), sigdecode=sigdecode_string
        )
        return True
    except Exception:
        return False
