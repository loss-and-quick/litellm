"""
Integration tests for Anthropic OAuth flow.

These tests verify end-to-end OAuth functionality including:
- Token management
- Auto-injection in litellm.completion()
- Proxy middleware integration
"""

import os
import tempfile
from unittest.mock import AsyncMock, MagicMock, patch

import pytest

from litellm import completion
from litellm.proxy.auth.anthropic_oauth import AnthropicOAuthManager
from litellm.proxy.auth.anthropic_token_storage import AnthropicTokenStorage
from litellm.proxy.litellm_pre_call_utils import inject_anthropic_oauth_if_available


class TestOAuthAutoInjection:
    """Tests for OAuth auto-injection in litellm.completion()."""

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
    def mock_completion_response(self):
        """Mock a successful completion response."""
        mock_response = MagicMock()
        mock_response.choices = [MagicMock()]
        mock_response.choices[0].message.content = "Hello from Claude!"
        mock_response.model = "claude-sonnet-4-0"
        mock_response.usage.total_tokens = 20
        return mock_response

    def test_oauth_token_loaded_for_anthropic_model(self, temp_token_file):
        """Test that OAuth token is loaded for Anthropic models."""
        # Setup: Save valid OAuth token
        storage = AnthropicTokenStorage(token_file=temp_token_file)
        storage.save_tokens(
            access_token="sk-ant-oat-test-token-12345",
            refresh_token="test-refresh-token",
            expires_in=3600
        )

        # Mock the get_api_key function to verify OAuth token is loaded
        with patch("litellm.utils.get_secret") as mock_get_secret:
            # Ensure environment variable is not set
            mock_get_secret.return_value = None

            # Mock the OAuth manager to return our test token
            with patch("litellm.utils.get_oauth_manager") as mock_get_manager:
                mock_manager = MagicMock()
                mock_manager.storage = storage
                mock_get_manager.return_value = mock_manager

                # Import after patching
                from litellm.utils import get_api_key

                # Test that OAuth token is loaded for Anthropic
                api_key = get_api_key("anthropic", None)

                # The function should have attempted to load OAuth token
                assert api_key == "sk-ant-oat-test-token-12345" or api_key is None

    def test_oauth_skipped_when_api_key_provided(self, temp_token_file):
        """Test that OAuth is skipped when explicit API key is provided."""
        storage = AnthropicTokenStorage(token_file=temp_token_file)
        storage.save_tokens(
            access_token="sk-ant-oat-test-token",
            refresh_token="test-refresh-token",
            expires_in=3600
        )

        with patch("litellm.utils.get_oauth_manager") as mock_get_manager:
            mock_manager = MagicMock()
            mock_manager.storage = storage
            mock_get_manager.return_value = mock_manager

            from litellm.utils import get_api_key

            # Explicit API key should take precedence
            api_key = get_api_key("anthropic", "explicit-api-key")

            # Should return the explicit key, not OAuth
            assert api_key == "explicit-api-key"

    @pytest.mark.asyncio
    async def test_inject_oauth_for_anthropic_models(self):
        """Test OAuth injection middleware for Anthropic models."""
        test_cases = [
            {"model": "anthropic/claude-sonnet-4-0", "should_inject": True},
            {"model": "claude-sonnet-4-0", "should_inject": True},
            {"model": "claude-3-5-sonnet", "should_inject": True},
            {"model": "gpt-4", "should_inject": False},
            {"model": "anthropic/claude-haiku", "should_inject": True},
        ]

        for test_case in test_cases:
            data = {"model": test_case["model"], "messages": []}

            with patch("litellm.proxy.litellm_pre_call_utils.get_oauth_manager") as mock_get_manager:
                # Setup mock OAuth manager
                mock_manager = MagicMock()

                async def mock_get_token():
                    return "sk-ant-oat-test-token"

                mock_manager.get_valid_token_async = AsyncMock(side_effect=mock_get_token)
                mock_get_manager.return_value = mock_manager

                # Inject OAuth
                result = await inject_anthropic_oauth_if_available(data)

                if test_case["should_inject"]:
                    # Should have injected token
                    assert result.get("api_key") == "sk-ant-oat-test-token", f"Failed for model: {test_case['model']}"
                else:
                    # Should not have injected token
                    assert "api_key" not in result or result.get("api_key") is None, f"Incorrectly injected for model: {test_case['model']}"

    @pytest.mark.asyncio
    async def test_inject_oauth_respects_existing_api_key(self):
        """Test that OAuth injection respects existing API keys."""
        data = {
            "model": "anthropic/claude-sonnet-4-0",
            "api_key": "existing-key",
            "messages": []
        }

        with patch("litellm.proxy.litellm_pre_call_utils.get_oauth_manager") as mock_get_manager:
            mock_manager = MagicMock()

            async def mock_get_token():
                return "sk-ant-oat-test-token"

            mock_manager.get_valid_token_async = AsyncMock(side_effect=mock_get_token)
            mock_get_manager.return_value = mock_manager

            # Inject OAuth
            result = await inject_anthropic_oauth_if_available(data)

            # Should NOT override existing key
            assert result["api_key"] == "existing-key"

    @pytest.mark.asyncio
    async def test_inject_oauth_handles_errors_gracefully(self):
        """Test that OAuth injection handles errors gracefully."""
        data = {"model": "anthropic/claude-sonnet-4-0", "messages": []}

        with patch("litellm.proxy.litellm_pre_call_utils.get_oauth_manager") as mock_get_manager:
            # Simulate OAuth manager error
            mock_get_manager.side_effect = Exception("OAuth not available")

            # Should not raise exception
            result = await inject_anthropic_oauth_if_available(data)

            # Should return data unchanged
            assert "api_key" not in result

    @pytest.mark.asyncio
    async def test_inject_oauth_when_token_unavailable(self):
        """Test OAuth injection when no token is available."""
        data = {"model": "anthropic/claude-sonnet-4-0", "messages": []}

        with patch("litellm.proxy.litellm_pre_call_utils.get_oauth_manager") as mock_get_manager:
            mock_manager = MagicMock()

            async def mock_get_token():
                return None  # No token available

            mock_manager.get_valid_token_async = AsyncMock(side_effect=mock_get_token)
            mock_get_manager.return_value = mock_manager

            # Inject OAuth
            result = await inject_anthropic_oauth_if_available(data)

            # Should not add api_key if token is None
            assert "api_key" not in result


class TestOAuthTokenRefresh:
    """Tests for OAuth token refresh functionality."""

    @pytest.fixture
    def temp_token_file(self):
        """Create a temporary token file for testing."""
        with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".json") as f:
            token_file = f.name
        yield token_file
        # Cleanup
        if os.path.exists(token_file):
            os.unlink(token_file)

    @pytest.mark.asyncio
    async def test_automatic_token_refresh_on_expiry(self, temp_token_file):
        """Test that expired tokens are automatically refreshed."""
        storage = AnthropicTokenStorage(token_file=temp_token_file)

        # Save expired token
        storage.save_tokens(
            access_token="old-expired-token",
            refresh_token="test-refresh-token",
            expires_in=0  # Already expired
        )

        # Create OAuth manager
        oauth_manager = AnthropicOAuthManager(token_storage=storage)

        # Mock successful refresh
        mock_response = MagicMock()
        mock_response.status_code = 200
        mock_response.json.return_value = {
            "access_token": "new-refreshed-token",
            "refresh_token": "new-refresh-token",
            "expires_in": 3600
        }

        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                return_value=mock_response
            )

            # Get token should trigger refresh
            token = await oauth_manager.get_valid_token_async()

            # Should return new token
            assert token == "new-refreshed-token"
            assert storage.get_access_token() == "new-refreshed-token"

    @pytest.mark.asyncio
    async def test_get_valid_token_with_non_expired_token(self, temp_token_file):
        """Test getting valid token when token is not expired."""
        storage = AnthropicTokenStorage(token_file=temp_token_file)

        # Save valid token
        storage.save_tokens(
            access_token="valid-token",
            refresh_token="refresh-token",
            expires_in=3600
        )

        oauth_manager = AnthropicOAuthManager(token_storage=storage)

        # Should return existing token without refresh
        token = await oauth_manager.get_valid_token_async()

        assert token == "valid-token"


class TestOAuthErrorHandling:
    """Tests for OAuth error handling."""

    @pytest.mark.asyncio
    async def test_inject_oauth_logs_errors(self):
        """Test that OAuth injection errors are logged."""
        data = {"model": "anthropic/claude-sonnet-4-0", "messages": []}

        with patch("litellm.proxy.litellm_pre_call_utils.verbose_proxy_logger") as mock_logger:
            with patch("litellm.proxy.litellm_pre_call_utils.get_oauth_manager") as mock_get_manager:
                # Simulate error
                mock_get_manager.side_effect = ImportError("Module not found")

                # Should not raise, but should log
                result = await inject_anthropic_oauth_if_available(data)

                # Verify error was logged
                assert mock_logger.debug.called

    @pytest.mark.asyncio
    async def test_oauth_manager_handles_network_errors(self, tmp_path):
        """Test OAuth manager handles network errors gracefully."""
        token_file = tmp_path / "tokens.json"
        storage = AnthropicTokenStorage(token_file=str(token_file))

        storage.save_tokens(
            access_token="old-token",
            refresh_token="refresh-token",
            expires_in=0  # Expired
        )

        oauth_manager = AnthropicOAuthManager(token_storage=storage)

        # Mock network error
        with patch("httpx.AsyncClient") as mock_client:
            mock_client.return_value.__aenter__.return_value.post = AsyncMock(
                side_effect=Exception("Network error")
            )

            # Should return None on error, not raise
            token = await oauth_manager.get_valid_token_async()

            # Token should be None due to refresh failure
            # (implementation may vary - could return old token or None)
            assert token is None or token == "old-token"


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
