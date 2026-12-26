"""Proof that a person approved one exact proposal.

The approval gate signs the content's fingerprint with a secret that models never see.
The MCP server checks the signature, so no MCP client can submit without that approval.
"""
import hashlib
import hmac
import json
import os
import secrets

_PROCESS_SECRET = secrets.token_hex(32)  # enough while everything runs in one process


def _secret() -> bytes:
    return (os.getenv("APPROVAL_SECRET") or _PROCESS_SECRET).encode()


def proposal_fingerprint(
    job_id: str, cover_letter: str, screening_answers: list[str], bid_amount_usd: float
) -> str:
    """Hash exactly what would be sent, so approval covers one version and no other."""
    content = [job_id, cover_letter, list(screening_answers), float(bid_amount_usd)]
    return hashlib.sha256(json.dumps(content).encode()).hexdigest()


def sign_approval(fingerprint: str) -> str:
    return hmac.new(_secret(), fingerprint.encode(), hashlib.sha256).hexdigest()


def is_approved(fingerprint: str, signature: str) -> bool:
    return hmac.compare_digest(sign_approval(fingerprint).encode(), signature.encode())
