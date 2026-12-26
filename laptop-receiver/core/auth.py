"""
Security and Authentication Module for Aniket Universal Typer.
Handles PIN-based device pairing, challenge-response authentication,
per-client brute-force lockout, and thread-safe session management.
"""

import hmac
import hashlib
import threading
import time
import secrets
from typing import Dict, Optional, Set, Tuple

CHALLENGE_TTL_SEC = 60.0
MAX_FAILED_ATTEMPTS = 5
LOCKOUT_DURATION_SEC = 30.0
MAX_TRACKED_CLIENTS = 1024
MAX_PENDING_CHALLENGES = 1024


class SecurityManager:
    """Manages pairing PIN, challenge salts, per-client lockouts, and active sessions."""

    def __init__(self, pin: str = "1234"):
        self._lock = threading.Lock()
        self.pin = str(pin).strip() if pin is not None else "1234"
        self.active_sessions: Set[str] = set()
        self.pending_challenges: Dict[str, float] = {}  # salt -> monotonic timestamp
        self._failed_attempts: Dict[str, int] = {}      # client_id -> count
        self._lockout_until: Dict[str, float] = {}      # client_id -> monotonic deadline

    def set_pin(self, pin: str) -> None:
        if not isinstance(pin, str) or not pin.strip():
            raise ValueError("PIN must be a non-empty string")
        with self._lock:
            self.pin = pin.strip()

    def get_pin(self) -> str:
        with self._lock:
            return self.pin

    def generate_challenge(self) -> str:
        """Generate a random salt for challenge-response handshake."""
        salt = secrets.token_hex(16)
        now = time.monotonic()
        with self._lock:
            self.pending_challenges = {
                s: t for s, t in self.pending_challenges.items()
                if now - t < CHALLENGE_TTL_SEC
            }
            if len(self.pending_challenges) >= MAX_PENDING_CHALLENGES:
                oldest_key = min(self.pending_challenges, key=self.pending_challenges.get)
                del self.pending_challenges[oldest_key]
            self.pending_challenges[salt] = now
        return salt

    def verify_auth(
        self,
        salt: str,
        provided_token: Optional[str] = None,
        raw_pin: Optional[str] = None,
        client_id: Optional[str] = None,
    ) -> Tuple[bool, str]:
        """
        Verify incoming auth request.
        Supports both HMAC challenge-response and direct PIN authentication.
        Applies brute-force lockout per client_id (defaults to global bucket if omitted).
        """
        bucket = client_id if isinstance(client_id, str) and client_id else "__global__"
        now = time.monotonic()

        with self._lock:
            # Prune stale lockout records periodically
            if len(self._lockout_until) > MAX_TRACKED_CLIENTS:
                self._lockout_until = {
                    k: v for k, v in self._lockout_until.items() if v > now
                }
                self._failed_attempts = {
                    k: v for k, v in self._failed_attempts.items()
                    if k in self._lockout_until
                }

            lockout_deadline = self._lockout_until.get(bucket, 0.0)
            if now < lockout_deadline:
                remaining = max(1, int(lockout_deadline - now))
                return False, f"Too many failed attempts. Locked out for {remaining}s."

            is_valid = False
            expected_pin = self.pin.strip()

            # Direct PIN match (only accept strings, never bool/int/list/dict)
            if raw_pin is not None and isinstance(raw_pin, str) and expected_pin:
                if hmac.compare_digest(raw_pin.strip(), expected_pin):
                    is_valid = True

            # HMAC challenge-response match (only for non-expired issued salts)
            if (
                not is_valid
                and provided_token is not None
                and isinstance(provided_token, str)
                and isinstance(salt, str)
                and expected_pin
            ):
                issued_at = self.pending_challenges.get(salt)
                if issued_at is not None and (now - issued_at < CHALLENGE_TTL_SEC):
                    expected_hmac = hmac.new(
                        expected_pin.encode("utf-8"),
                        salt.encode("utf-8"),
                        hashlib.sha256,
                    ).hexdigest()
                    if hmac.compare_digest(provided_token.strip(), expected_hmac):
                        is_valid = True

            if salt in self.pending_challenges:
                del self.pending_challenges[salt]

            if is_valid:
                self._failed_attempts.pop(bucket, None)
                self._lockout_until.pop(bucket, None)
                session_token = secrets.token_hex(24)
                self.active_sessions.add(session_token)
                return True, session_token

            attempts = self._failed_attempts.get(bucket, 0) + 1
            self._failed_attempts[bucket] = attempts
            if attempts >= MAX_FAILED_ATTEMPTS:
                self._lockout_until[bucket] = now + LOCKOUT_DURATION_SEC
                self._failed_attempts[bucket] = 0
            return False, "Invalid PIN"

    @property
    def failed_attempts(self) -> int:
        """Backward-compatible count for the global bucket."""
        with self._lock:
            return self._failed_attempts.get("__global__", 0)

    def is_session_valid(self, session_token: str) -> bool:
        if not isinstance(session_token, str):
            return False
        with self._lock:
            return session_token in self.active_sessions

    def revoke_session(self, session_token: str) -> None:
        with self._lock:
            self.active_sessions.discard(session_token)
