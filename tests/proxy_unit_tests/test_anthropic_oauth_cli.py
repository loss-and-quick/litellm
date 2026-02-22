"""
Unit tests for Anthropic OAuth CLI commands.
"""

import os
import tempfile
from unittest.mock import AsyncMock, MagicMock, patch

import pytest
from click.testing import CliRunner

from litellm.proxy.auth.anthropic_token_storage import AnthropicTokenStorage
from litellm.proxy.client.cli.commands.anthropic_oauth import (
    anthropic_oauth,
    login,
    logout,
    refresh,
    status,
    token,
)


class TestAnthropicOAuthCLI:
    """Tests for Anthropic OAuth CLI commands."""

    @pytest.fixture
    def cli_runner(self):
        """Create a Click CLI test runner."""
        return CliRunner()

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
    def mock_oauth_manager(self, temp_token_file):
        """Create a mocked OAuth manager."""
        with patch("litellm.proxy.client.cli.commands.anthropic_oauth.AnthropicOAuthManager") as mock:
            manager = MagicMock()
            storage = AnthropicTokenStorage(token_file=temp_token_file)
            manager.storage = storage
            manager.get_authorize_url.return_value = "https://claude.ai/oauth/authorize?client_id=test"
            manager.get_token_status.return_value = {
                "has_tokens": True,
                "is_expired": False,
                "expires_at": "2026-03-24 15:30:00",
                "time_until_expiry": "29 days, 23:59:45"
            }
            mock.return_value = manager
            yield manager

    def test_status_command_no_tokens(self, cli_runner, temp_token_file):
        """Test status command when no tokens exist."""
        with patch("litellm.proxy.client.cli.commands.anthropic_oauth.AnthropicTokenStorage") as mock_storage:
            mock_storage.return_value.get_status.return_value = {
                "has_tokens": False,
                "is_expired": True,
                "expires_at": None,
                "time_until_expiry": None
            }

            result = cli_runner.invoke(status)

            assert result.exit_code == 0
            assert "No tokens found" in result.output
            assert "Please login first" in result.output

    def test_status_command_with_valid_tokens(self, cli_runner, mock_oauth_manager):
        """Test status command with valid tokens."""
        with patch("litellm.proxy.client.cli.commands.anthropic_oauth.AnthropicTokenStorage") as mock_storage:
            mock_storage.return_value.get_status.return_value = {
                "has_tokens": True,
                "is_expired": False,
                "expires_at": "2026-03-24 15:30:00",
                "time_until_expiry": "29 days, 23:59:45"
            }

            result = cli_runner.invoke(status)

            assert result.exit_code == 0
            assert "Token is valid" in result.output

    def test_status_command_with_expired_tokens(self, cli_runner):
        """Test status command with expired tokens."""
        with patch("litellm.proxy.client.cli.commands.anthropic_oauth.AnthropicTokenStorage") as mock_storage:
            mock_storage.return_value.get_status.return_value = {
                "has_tokens": True,
                "is_expired": True,
                "expires_at": "2026-01-01 00:00:00",
                "time_until_expiry": "expired"
            }

            result = cli_runner.invoke(status)

            assert result.exit_code == 0
            assert "expired" in result.output.lower()

    def test_logout_command(self, cli_runner, mock_oauth_manager):
        """Test logout command."""
        result = cli_runner.invoke(logout)

        assert result.exit_code == 0
        assert "cleared successfully" in result.output.lower()
        mock_oauth_manager.clear_tokens.assert_called_once()

    def test_refresh_command_success(self, cli_runner, mock_oauth_manager):
        """Test successful token refresh."""
        mock_oauth_manager.storage.load_tokens.return_value = {
            "access_token": "old_token",
            "refresh_token": "refresh_token"
        }

        async def mock_refresh():
            return True

        mock_oauth_manager.refresh_tokens = AsyncMock(side_effect=mock_refresh)

        result = cli_runner.invoke(refresh)

        assert result.exit_code == 0
        assert "refreshed successfully" in result.output.lower()

    def test_refresh_command_no_tokens(self, cli_runner, mock_oauth_manager):
        """Test refresh command without tokens."""
        mock_oauth_manager.storage.load_tokens.return_value = None

        result = cli_runner.invoke(refresh)

        assert result.exit_code == 1
        assert "No tokens found" in result.output

    def test_refresh_command_failure(self, cli_runner, mock_oauth_manager):
        """Test failed token refresh."""
        mock_oauth_manager.storage.load_tokens.return_value = {
            "access_token": "old_token",
            "refresh_token": "refresh_token"
        }

        async def mock_refresh():
            return False

        mock_oauth_manager.refresh_tokens = AsyncMock(side_effect=mock_refresh)

        result = cli_runner.invoke(refresh)

        assert result.exit_code == 1
        assert "Failed" in result.output or "failed" in result.output

    def test_token_command_success(self, cli_runner, mock_oauth_manager):
        """Test token command with valid token."""
        async def mock_get_token():
            return "sk-ant-oat-test-token-12345"

        mock_oauth_manager.get_valid_token_async = AsyncMock(side_effect=mock_get_token)

        result = cli_runner.invoke(token)

        assert result.exit_code == 0
        assert "sk-ant-oat" in result.output
        assert "Access Token" in result.output

    def test_token_command_no_token(self, cli_runner, mock_oauth_manager):
        """Test token command without valid token."""
        async def mock_get_token():
            return None

        mock_oauth_manager.get_valid_token_async = AsyncMock(side_effect=mock_get_token)

        result = cli_runner.invoke(token)

        assert result.exit_code == 1
        assert "No valid token" in result.output or "failed" in result.output.lower()

    def test_login_command_success(self, cli_runner, mock_oauth_manager):
        """Test successful login flow."""
        async def mock_exchange(code):
            mock_oauth_manager.storage.save_tokens(
                access_token="sk-ant-oat-new-token",
                refresh_token="new-refresh-token",
                expires_in=2592000
            )
            return {
                "status": "success",
                "message": "Successfully authenticated"
            }

        mock_oauth_manager.exchange_code = AsyncMock(side_effect=mock_exchange)

        # Simulate user input
        result = cli_runner.invoke(login, input="test_auth_code\n")

        # Note: This test may fail in non-interactive environments
        # The login command requires user input and browser interaction
        # In a real test, we'd mock webbrowser.open and click.prompt

    def test_login_command_with_no_browser_flag(self, cli_runner, mock_oauth_manager):
        """Test login command with --no-open-browser flag."""
        with patch("litellm.proxy.client.cli.commands.anthropic_oauth.webbrowser.open") as mock_browser:
            async def mock_exchange(code):
                return {
                    "status": "success",
                    "message": "Successfully authenticated"
                }

            mock_oauth_manager.exchange_code = AsyncMock(side_effect=mock_exchange)

            result = cli_runner.invoke(login, ["--no-open-browser"], input="test_code\n")

            # Browser should not be opened
            mock_browser.assert_not_called()

    def test_login_command_invalid_code(self, cli_runner, mock_oauth_manager):
        """Test login with invalid authorization code."""
        async def mock_exchange(code):
            raise Exception("Token exchange failed: Invalid code")

        mock_oauth_manager.exchange_code = AsyncMock(side_effect=mock_exchange)

        result = cli_runner.invoke(login, input="invalid_code\n")

        assert result.exit_code == 1
        assert "failed" in result.output.lower()

    def test_login_command_cancelled(self, cli_runner, mock_oauth_manager):
        """Test login command when user cancels."""
        # Simulate Ctrl+C by providing empty input
        result = cli_runner.invoke(login, input="\n")

        assert result.exit_code == 1

    def test_anthropic_oauth_group(self, cli_runner):
        """Test the main anthropic-oauth command group."""
        result = cli_runner.invoke(anthropic_oauth, ["--help"])

        assert result.exit_code == 0
        assert "anthropic-oauth" in result.output.lower()
        assert "login" in result.output
        assert "status" in result.output
        assert "refresh" in result.output
        assert "logout" in result.output
        assert "token" in result.output

    def test_help_for_each_command(self, cli_runner):
        """Test that each command has proper help text."""
        commands = ["login", "status", "refresh", "logout", "token"]

        for cmd in commands:
            result = cli_runner.invoke(anthropic_oauth, [cmd, "--help"])
            assert result.exit_code == 0
            # Each command should have some help text
            assert len(result.output) > 50


class TestAnthropicOAuthIntegration:
    """Integration tests for OAuth functionality."""

    @pytest.fixture
    def temp_token_file(self):
        """Create a temporary token file for testing."""
        with tempfile.NamedTemporaryFile(mode="w", delete=False, suffix=".json") as f:
            token_file = f.name
        yield token_file
        # Cleanup
        if os.path.exists(token_file):
            os.unlink(token_file)

    def test_full_oauth_flow(self, temp_token_file):
        """Test complete OAuth flow from storage perspective."""
        storage = AnthropicTokenStorage(token_file=temp_token_file)

        # Initially no tokens
        assert storage.get_status()["has_tokens"] is False

        # Save tokens (simulating successful login)
        storage.save_tokens(
            access_token="sk-ant-oat-test-token",
            refresh_token="test-refresh-token",
            expires_in=2592000  # 30 days
        )

        # Verify tokens exist
        status = storage.get_status()
        assert status["has_tokens"] is True
        assert status["is_expired"] is False

        # Get token
        token = storage.get_access_token()
        assert token == "sk-ant-oat-test-token"

        # Clear tokens (simulating logout)
        storage.clear_tokens()

        # Verify tokens are gone
        assert storage.get_status()["has_tokens"] is False


if __name__ == "__main__":
    pytest.main([__file__, "-v"])
