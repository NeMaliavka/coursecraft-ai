"""Авторизация по email (whitelist) для всех каналов CourseCraft AI."""

import json
import logging
import re
from pathlib import Path
from typing import Optional

from .config import DATA_DIR

logger = logging.getLogger(__name__)

EMAIL_RE = re.compile(r"^[a-zA-Z0-9_.+-]+@[a-zA-Z0-9-]+\.[a-zA-Z0-9-.]+$")

ALLOWED_EMAILS_PATH = DATA_DIR / "allowed_emails.txt"
BINDINGS_PATH = DATA_DIR / "auth_bindings.json"


class AuthManager:
    """Управляет whitelist email и привязками user_id → email."""

    def __init__(self):
        self._allowed: set[str] = set()
        self._bindings: dict[str, dict[str, str]] = {
            "telegram": {},
            "vk": {},
            "streamlit": {},
        }
        self._load()

    # ------------------------------------------------------------------ #
    #  Persistence
    # ------------------------------------------------------------------ #

    def _load(self):
        if ALLOWED_EMAILS_PATH.exists():
            raw = ALLOWED_EMAILS_PATH.read_text(encoding="utf-8")
            for line in raw.splitlines():
                line = line.strip()
                if line and not line.startswith("#"):
                    self._allowed.add(line.lower())
            logger.info("Loaded %s allowed emails", len(self._allowed))
        else:
            ALLOWED_EMAILS_PATH.write_text("# Add one email per line\n", encoding="utf-8")

        if BINDINGS_PATH.exists():
            try:
                self._bindings = json.loads(BINDINGS_PATH.read_text(encoding="utf-8"))
            except json.JSONDecodeError:
                logger.warning("Corrupted bindings file, resetting")
                self._bindings = {k: {} for k in self._bindings}
            self._save_bindings()

    def _save_bindings(self):
        BINDINGS_PATH.write_text(
            json.dumps(self._bindings, ensure_ascii=False, indent=2),
            encoding="utf-8",
        )

    # ------------------------------------------------------------------ #
    #  Helpers
    # ------------------------------------------------------------------ #

    @staticmethod
    def validate_email(email: str) -> bool:
        return bool(EMAIL_RE.match(email.strip()))

    def is_allowed(self, email: str) -> bool:
        return email.strip().lower() in self._allowed

    # ------------------------------------------------------------------ #
    #  User auth
    # ------------------------------------------------------------------ #

    def is_user_authorized(self, user_id: int | str, platform: str) -> bool:
        return str(user_id) in self._bindings.get(platform, {})

    def get_user_email(self, user_id: int | str, platform: str) -> Optional[str]:
        return self._bindings.get(platform, {}).get(str(user_id))

    def authorize(self, user_id: int | str, email: str, platform: str) -> bool:
        email = email.strip().lower()
        if not self.validate_email(email):
            return False
        if not self.is_allowed(email):
            return False
        self._bindings.setdefault(platform, {})[str(user_id)] = email
        self._save_bindings()
        logger.info("Authorized %s user %s with email %s", platform, user_id, email)
        return True

    def logout(self, user_id: int | str, platform: str):
        self._bindings.get(platform, {}).pop(str(user_id), None)
        self._save_bindings()

    # ------------------------------------------------------------------ #
    #  Admin
    # ------------------------------------------------------------------ #

    def add_allowed_email(self, email: str) -> bool:
        email = email.strip().lower()
        if not self.validate_email(email):
            return False
        self._allowed.add(email)
        lines = ["# Add one email per line"]
        lines.extend(sorted(self._allowed))
        ALLOWED_EMAILS_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
        return True

    def remove_allowed_email(self, email: str) -> bool:
        email = email.strip().lower()
        if email not in self._allowed:
            return False
        self._allowed.discard(email)
        lines = ["# Add one email per line"]
        lines.extend(sorted(self._allowed))
        ALLOWED_EMAILS_PATH.write_text("\n".join(lines) + "\n", encoding="utf-8")
        # revoke bindings for this email
        for platform in self._bindings:
            to_remove = [
                uid for uid, em in self._bindings[platform].items()
                if em == email
            ]
            for uid in to_remove:
                self._bindings[platform].pop(uid, None)
        self._save_bindings()
        return True

    def list_allowed(self) -> list[str]:
        return sorted(self._allowed)
