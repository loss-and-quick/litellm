"""
OAuth authentication manager for Anthropic Claude Max/Pro subscriptions.

Implements PKCE OAuth flow for authenticating with Anthropic via Claude Pro/Max.
"""

import base64
import hashlib
import json
import secrets
import tempfile
from pathlib import Path
from typing import Any, Dict, Optional, Tuple
from urllib.parse import urlencode

import httpx

from litellm._logging import verbose_proxy_logger

from .anthropic_token_storage import AnthropicTokenStorage

# OAuth Configuration
ANTHROPIC_OAUTH_CLIENT_ID = "9d1c250a-e61b-44d9-88ed-5944d1962f5e"
ANTHROPIC_OAUTH_REDIRECT_URI = "https://console.anthropic.com/oauth/code/callback"
ANTHROPIC_OAUTH_SCOPES = "org:create_api_key user:profile user:inference"
ANTHROPIC_OAUTH_AUTH_BASE = "https://claude.ai"
ANTHROPIC_OAUTH_TOKEN_BASE = "https://console.anthropic.com"


class AnthropicOAuthManager:
    """OAuth PKCE flow implementation for Anthropic."""

    def __init__(self, token_storage: Optional[AnthropicTokenStorage] = None):
        """
        Initialize OAuth manager.

        Args:
            token_storage: Optional token storage instance
        """
        self.storage = token_storage or AnthropicTokenStorage()
        self.code_verifier: Optional[str] = None
        self.state: Optional[str] = None
        self.pkce_file = (
            Path(tempfile.gettempdir()) / "litellm_anthropic_oauth_pkce.json"
        )

    def _save_pkce(self):
        """Save PKCE values temporarily for callback processing."""
        self.pkce_file.write_text(
            json.dumps({"code_verifier": self.code_verifier, "state": self.state})
        )

    def _load_pkce(self) -> Tuple[Optional[str], Optional[str]]:
        """
        Load saved PKCE values.

        Returns:
            Tuple of (code_verifier, state)
        """
        if self.pkce_file.exists():
            try:
                data = json.loads(self.pkce_file.read_text())
                return data.get("code_verifier"), data.get("state")
            except (json.JSONDecodeError, IOError):
                pass
        return None, None

    def _clear_pkce(self):
        """Clear PKCE values after use."""
        if self.pkce_file.exists():
            self.pkce_file.unlink()

    def generate_pkce(self) -> Tuple[str, str]:
        """
        Generate PKCE code verifier and challenge.

        Returns:
            Tuple of (code_verifier, code_challenge)
        """
        # Generate high-entropy code_verifier (43-128 chars)
        code_verifier = (
            base64.urlsafe_b64encode(secrets.token_bytes(32))
            .decode("utf-8")
            .rstrip("=")
        )

        # Create code_challenge using SHA-256
        challenge_bytes = hashlib.sha256(code_verifier.encode("utf-8")).digest()
        code_challenge = (
            base64.urlsafe_b64encode(challenge_bytes).decode("utf-8").rstrip("=")
        )

        return code_verifier, code_challenge

    def get_authorize_url(self) -> str:
        """
        Construct OAuth authorize URL with PKCE.

        Returns:
            Authorization URL to redirect user to
        """
        self.code_verifier, code_challenge = self.generate_pkce()
        # Claude Code uses the verifier as the state
        self.state = self.code_verifier

        # Save PKCE values for later use in callback
        self._save_pkce()

        params = {
            "code": "true",  # Critical parameter from Claude Code
            "client_id": ANTHROPIC_OAUTH_CLIENT_ID,
            "response_type": "code",
            "redirect_uri": ANTHROPIC_OAUTH_REDIRECT_URI,
            "scope": ANTHROPIC_OAUTH_SCOPES,
            "code_challenge": code_challenge,
            "code_challenge_method": "S256",
            "state": self.state,
        }

        # Use claude.ai for authorization (Claude Pro/Max)
        return f"{ANTHROPIC_OAUTH_AUTH_BASE}/oauth/authorize?{urlencode(params)}"

    async def exchange_code(self, code: str) -> Dict[str, Any]:
        """
        Exchange authorization code for tokens.

        Args:
            code: Authorization code from callback (may include state as "code#state")

        Returns:
            Dict with status and message

        Raises:
            Exception: If token exchange fails
        """
        # Split the code and state (they come as "code#state")
        parts = code.split("#")
        actual_code = parts[0]
        state = parts[1] if len(parts) > 1 else None

        # Load saved PKCE verifier if not already loaded
        if not self.code_verifier:
            self.code_verifier, self.state = self._load_pkce()

        if not self.code_verifier:
            raise ValueError("No PKCE verifier found. Start login flow first.")

        # Use the state from the code if available, otherwise use saved state
        if not state:
            state = self.state

        async with httpx.AsyncClient() as client:
            response = await client.post(
                f"{ANTHROPIC_OAUTH_TOKEN_BASE}/v1/oauth/token",
                json={
                    "code": actual_code,
                    "state": state,
                    "grant_type": "authorization_code",
                    "client_id": ANTHROPIC_OAUTH_CLIENT_ID,
                    "redirect_uri": ANTHROPIC_OAUTH_REDIRECT_URI,
                    "code_verifier": self.code_verifier,
                },
                headers={"Content-Type": "application/json"},
            )

        if response.status_code != 200:
            error_detail = response.text
            raise Exception(
                f"Token exchange failed: {response.status_code} - {error_detail}"
            )

        token_data = response.json()

        # Store tokens securely
        self.storage.save_tokens(
            access_token=token_data["access_token"],
            refresh_token=token_data["refresh_token"],
            expires_in=token_data.get("expires_in", 3600),
        )

        # Clear PKCE values after successful exchange
        self._clear_pkce()
        self.code_verifier = None
        self.state = None

        verbose_proxy_logger.info("Successfully obtained OAuth tokens for Anthropic")
        return {"status": "success", "message": "Tokens obtained successfully"}

    async def refresh_tokens(self) -> bool:
        """
        Refresh expired tokens.

        Returns:
            True if refresh successful, False otherwise
        """
        refresh_token = self.storage.get_refresh_token()
        if not refresh_token:
            verbose_proxy_logger.warning(
                "No refresh token available for Anthropic OAuth refresh"
            )
            return False

        verbose_proxy_logger.info("Attempting to refresh Anthropic OAuth tokens...")
        async with httpx.AsyncClient() as client:
            try:
                response = await client.post(
                    f"{ANTHROPIC_OAUTH_TOKEN_BASE}/v1/oauth/token",
                    json={
                        "grant_type": "refresh_token",
                        "refresh_token": refresh_token,
                        "client_id": ANTHROPIC_OAUTH_CLIENT_ID,
                    },
                    headers={"Content-Type": "application/json"},
                )

                if response.status_code != 200:
                    verbose_proxy_logger.error(
                        f"Anthropic OAuth token refresh failed with status {response.status_code}: {response.text}"
                    )
                    return False

                token_data = response.json()

                # Update stored tokens
                self.storage.save_tokens(
                    access_token=token_data["access_token"],
                    refresh_token=token_data["refresh_token"],
                    expires_in=token_data.get("expires_in", 3600),
                )

                verbose_proxy_logger.info(
                    "Successfully refreshed Anthropic OAuth tokens"
                )
                return True
            except Exception as e:
                verbose_proxy_logger.error(
                    f"Anthropic OAuth token refresh failed with exception: {e}"
                )
                return False

    async def get_valid_token_async(self) -> Optional[str]:
        """
        Get a valid access token, refreshing if necessary (async version).

        Returns:
            Valid access token or None if unavailable
        """
        if not self.storage.is_token_expired():
            return self.storage.get_access_token()

        verbose_proxy_logger.info(
            "Anthropic OAuth token expired, attempting automatic refresh..."
        )
        # Try to refresh
        if await self.refresh_tokens():
            return self.storage.get_access_token()

        verbose_proxy_logger.error(
            "Failed to refresh Anthropic OAuth token automatically"
        )
        return None

    def get_token_status(self) -> Dict[str, Any]:
        """
        Get current token status.

        Returns:
            Dict with token status information
        """
        return self.storage.get_status()

    def clear_tokens(self):
        """Clear all stored tokens and PKCE data."""
        self.storage.clear_tokens()
        self._clear_pkce()
        self.code_verifier = None
        self.state = None
        verbose_proxy_logger.info("Cleared Anthropic OAuth tokens")


# Global instance for use across the proxy
_global_oauth_manager: Optional[AnthropicOAuthManager] = None


def get_oauth_manager() -> AnthropicOAuthManager:
    """
    Get or create the global OAuth manager instance.

    Returns:
        Global AnthropicOAuthManager instance
    """
    global _global_oauth_manager
    if _global_oauth_manager is None:
        _global_oauth_manager = AnthropicOAuthManager()
    return _global_oauth_manager
