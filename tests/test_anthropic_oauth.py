"""
Unit tests for Anthropic OAuth functionality.
"""

import json
import os
import tempfile
from pathlib import Path
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from litellm.proxy.auth.anthropic_oauth import (
    ANTHROPIC_OAUTH_CLIENT_ID,
    ANTHROPIC_OAUTH_SCOPES,
    AnthropicOAuthManager,
)
from litellm.proxy.auth.anthropic_token_storage import AnthropicTokenStorage


class TestAnthropicTokenStorage:
    """Tests for AnthropicTokenStorage class."""

    @pytest.fixture
    def temp_token_file(self):
        """Create a temporary token file for testing."""
        with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".json") as f:
            token_file = f.name
        yield token_file
        # Cleanup
        if os.path.exists(token_file):
            os.unlink(token_file)

    def test_save_and_load_tokens(self, temp_token_file):
        """Test saving and loading tokens."""
        storage = AnthropicTokenStorage(token_file=temp_token_file)

        # Save tokens
        storage.save_tokens(
            access_token="test_access_token",
            refresh_token="test_refresh_token",
            expires_in=3600,
        )

        # Load tokens
        tokens = storage.load_tokens()
        assert tokens is not None
        assert tokens["access_token"] == "test_access_token"
        assert tokens["refresh_token"] == "test_refresh_token"
        assert "expires_at" in tokens

    def test_get_access_token(self, temp_token_file):
        """Test getting access token."""
        storage = AnthropicTokenStorage(token_file=temp_token_file)

        # Save tokens with long expiry
        storage.save_tokens(
            access_token="test_access_token",
            refresh_token="test_refresh_token",
            expires_in=3600,  # 1 hour
        )

        # Get access token
        token = storage.get_access_token()
        assert token == "test_access_token"

    def test_get_refresh_token(self, temp_token_file):
        """Test getting refresh token."""
        storage = AnthropicTokenStorage(token_file=temp_token_file)

        storage.save_tokens(
            access_token="test_access_token",
            refresh_token="test_refresh_token",
            expires_in=3600,
        )

        refresh_token = storage.get_refresh_token()
        assert refresh_token == "test_refresh_token"

    def test_is_token_expired(self, temp_token_file):
        """Test token expiration check."""
        storage = AnthropicTokenStorage(token_file=temp_token_file)

        # Save tokens with short expiry
        storage.save_tokens(
            access_token="test_access_token",
            refresh_token="test_refresh_token",
            expires_in=1,  # 1 second
        )

        # Token should not be expired immediately
        assert not storage.is_token_expired()

        # Wait for expiration (with buffer)
        import time

        time.sleep(2)

        # Token should now be expired
        assert storage.is_token_expired()

    def test_clear_tokens(self, temp_token_file):
        """Test clearing tokens."""
        storage = AnthropicTokenStorage(token_file=temp_token_file)

        storage.save_tokens(
            access_token="test_access_token",
            refresh_token="test_refresh_token",
            expires_in=3600,
        )

        # Verify tokens exist
        assert storage.load_tokens() is not None

        # Clear tokens
        storage.clear_tokens()

        # Verify tokens are gone
        assert storage.load_tokens() is None

    def test_get_status(self, temp_token_file):
        """Test getting token status."""
        storage = AnthropicTokenStorage(token_file=temp_token_file)

        # No tokens
        status = storage.get_status()
        assert status["has_tokens"] is False
        assert status["is_expired"] is True

        # With tokens
        storage.save_tokens(
            access_token="test_access_token",
            refresh_token="test_refresh_token",
            expires_in=3600,
        )

        status = storage.get_status()
        assert status["has_tokens"] is True
        assert status["is_expired"] is False
        assert "expires_at" in status
        assert "time_until_expiry" in status


class TestAnthropicOAuthManager:
    """Tests for AnthropicOAuthManager class."""

    @pytest.fixture
    def temp_token_file(self):
        """Create a temporary token file for testing."""
        with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".json") as f:
            token_file = f.name
        yield token_file
        # Cleanup
        if os.path.exists(token_file):
            os.unlink(token_file)

    @pytest.fixture
    def oauth_manager(self, temp_token_file):
        """Create OAuth manager with temporary storage."""
        storage = AnthropicTokenStorage(token_file=temp_token_file)
        return AnthropicOAuthManager(token_storage=storage)

    def test_generate_pkce(self, oauth_manager):
        """Test PKCE code generation."""
        code_verifier, code_challenge = oauth_manager.generate_pkce()

        # Verify code_verifier length
        assert len(code_verifier) >= 43
        assert len(code_verifier) <= 128

        # Verify code_challenge is different from verifier
        assert code_challenge != code_verifier

        # Verify both are base64url encoded
        assert all(c in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_" for c in code_verifier)
        assert all(c in "ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz0123456789-_" for c in code_challenge)

    def test_get_authorize_url(self, oauth_manager):
        """Test authorization URL generation."""
        auth_url = oauth_manager.get_authorize_url()

        # Verify URL components
        assert auth_url.startswith("https://claude.ai/oauth/authorize?")
        assert f"client_id={ANTHROPIC_OAUTH_CLIENT_ID}" in auth_url
        assert "response_type=code" in auth_url
        assert "code_challenge=" in auth_url
        assert "code_challenge_method=S256" in auth_url
        assert f"scope={ANTHROPIC_OAUTH_SCOPES.replace(' ', '+')}" in auth_url

    @pytest.mark.asyncio
    async def test_exchange_code_success(self, oauth_manager):
        """Test successful code exchange."""
        # Mock HTTP response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "access_token": "sk-ant-oat-test-token",
            "refresh_token": "test-refresh-token",
            "expires_in": 3600,
        }

        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )

            # Setup PKCE
            oauth_manager.get_authorize_url()

            # Exchange code
            result = await oauth_manager.exchange_code("test_code#test_state")

            assert result["status"] == "success"
            assert oauth_manager.storage.get_access_token() == "sk-ant-oat-test-token"

    @pytest.mark.asyncio
    async def test_exchange_code_failure(self, oauth_manager):
        """Test failed code exchange."""
        # Mock HTTP error response
        mock_response = MagicMock()
        mock_response.status_code = 400
        mock_response.text = "Invalid code"

        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )

            # Setup PKCE
            oauth_manager.get_authorize_url()

            # Exchange code should raise exception
            with pytest.raises(Exception) as exc_info:
                await oauth_manager.exchange_code("invalid_code")

            assert "Token exchange failed" in str(exc_info.value)

    @pytest.mark.asyncio
    async def test_refresh_tokens_success(self, oauth_manager):
        """Test successful token refresh."""
        # Save initial tokens
        oauth_manager.storage.save_tokens(
            access_token="old_token",
            refresh_token="test_refresh_token",
            expires_in=3600,
        )

        # Mock HTTP response
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "access_token": "new_token",
            "refresh_token": "new_refresh_token",
            "expires_in": 3600,
        }

        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )

            success = await oauth_manager.refresh_tokens()

            assert success is True
            assert oauth_manager.storage.get_access_token() == "new_token"

    @pytest.mark.asyncio
    async def test_refresh_tokens_no_refresh_token(self, oauth_manager):
        """Test token refresh without refresh token."""
        # Don't save any tokens
        success = await oauth_manager.refresh_tokens()
        assert success is False

    @pytest.mark.asyncio
    async def test_get_valid_token_async(self, oauth_manager):
        """Test getting valid token asynchronously."""
        # Save valid token
        oauth_manager.storage.save_tokens(
            access_token="valid_token",
            refresh_token="refresh_token",
            expires_in=3600,
        )

        token = await oauth_manager.get_valid_token_async()
        assert token == "valid_token"

    def test_clear_tokens(self, oauth_manager):
        """Test clearing tokens."""
        # Save tokens
        oauth_manager.storage.save_tokens(
            access_token="test_token",
            refresh_token="refresh_token",
            expires_in=3600,
        )

        # Clear
        oauth_manager.clear_tokens()

        # Verify cleared
        assert oauth_manager.storage.get_access_token() is None


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
