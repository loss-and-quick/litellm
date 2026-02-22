"""
Token storage for Anthropic OAuth tokens.

Handles secure storage and retrieval of OAuth tokens with expiration management.
"""

import json
import os
import platform
import time
from datetime import datetime
from pathlib import Path
from typing import Any, Dict, Optional


class AnthropicTokenStorage:
    """Secure token storage with file permissions for Anthropic OAuth tokens."""

    def __init__(self, token_file: Optional[str] = None):
        """
        Initialize token storage.

        Args:
            token_file: Optional path to token file. Defaults to ~/.litellm/anthropic_oauth_tokens.json
        """
        if token_file is None:
            token_file = str(
                Path.home() / ".litellm" / "anthropic_oauth_tokens.json"
            )
        self.token_path = Path(token_file).expanduser()
        self._ensure_secure_directory()

    def _ensure_secure_directory(self):
        """Create parent directory with secure permissions."""
        parent_dir = self.token_path.parent
        if not parent_dir.exists():
            parent_dir.mkdir(parents=True, exist_ok=True)
            # Set directory permissions to 700 on Unix-like systems
            if platform.system() != "Windows":
                os.chmod(parent_dir, 0o700)

    def save_tokens(self, access_token: str, refresh_token: str, expires_in: int):
        """
        Save tokens with computed expiry time.

        Args:
            access_token: OAuth access token
            refresh_token: OAuth refresh token
            expires_in: Token lifetime in seconds
        """
        expires_at = int(time.time()) + expires_in
        data = {
            "access_token": access_token,
            "refresh_token": refresh_token,
            "expires_at": expires_at,
            "updated_at": datetime.utcnow().isoformat(),
        }

        # Write tokens to file
        self.token_path.write_text(json.dumps(data, indent=2))

        # Set file permissions to 600 on Unix-like systems
        if platform.system() != "Windows":
            os.chmod(self.token_path, 0o600)

    def load_tokens(self) -> Optional[Dict[str, Any]]:
        """
        Load tokens from storage.

        Returns:
            Dict with token data or None if not found
        """
        if not self.token_path.exists():
            return None

        try:
            return json.loads(self.token_path.read_text())
        except (json.JSONDecodeError, IOError):
            return None

    def clear_tokens(self):
        """Remove stored tokens."""
        if self.token_path.exists():
            self.token_path.unlink()

    def is_token_expired(self) -> bool:
        """
        Check if the stored token is expired.

        Returns:
            True if token is expired or doesn't exist
        """
        tokens = self.load_tokens()
        if not tokens:
            return True

        expires_at = tokens.get("expires_at", 0)
        # Add 60 second buffer before expiry
        return int(time.time()) >= (expires_at - 60)

    def get_access_token(self) -> Optional[str]:
        """
        Get the current access token if valid.

        Returns:
            Access token or None if expired/not found
        """
        tokens = self.load_tokens()
        if not tokens:
            return None

        if self.is_token_expired():
            return None

        return tokens.get("access_token")

    def get_refresh_token(self) -> Optional[str]:
        """
        Get the refresh token.

        Returns:
            Refresh token or None if not found
        """
        tokens = self.load_tokens()
        if not tokens:
            return None
        return tokens.get("refresh_token")

    def get_status(self) -> Dict[str, Any]:
        """
        Get token status without exposing secrets.

        Returns:
            Dict with status information
        """
        tokens = self.load_tokens()
        if not tokens:
            return {
                "has_tokens": False,
                "is_expired": True,
                "expires_at": None,
                "time_until_expiry": "No tokens",
            }

        expires_at = tokens.get("expires_at", 0)
        current_time = int(time.time())

        # Convert timestamp to ISO format string for display
        expires_dt = datetime.fromtimestamp(expires_at)
        expires_str = expires_dt.isoformat()

        if current_time >= expires_at:
            time_since = current_time - expires_at
            hours_since = time_since // 3600
            mins_since = (time_since % 3600) // 60

            if hours_since > 0:
                time_str = f"{hours_since}h {mins_since}m ago"
            else:
                time_str = f"{mins_since}m ago"

            return {
                "has_tokens": True,
                "is_expired": True,
                "expires_at": expires_str,
                "time_until_expiry": time_str,
            }

        time_remaining = expires_at - current_time
        hours = time_remaining // 3600
        minutes = (time_remaining % 3600) // 60

        if hours > 0:
            time_str = f"{hours}h {minutes}m"
        else:
            time_str = f"{minutes}m"

        return {
            "has_tokens": True,
            "is_expired": False,
            "expires_at": expires_str,
            "time_until_expiry": time_str,
            "expires_in_seconds": time_remaining,
        }

    @property
    def token_file(self) -> Path:
        """Get the token file path."""
        return self.token_path
