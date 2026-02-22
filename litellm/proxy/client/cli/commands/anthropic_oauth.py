"""
Anthropic OAuth authentication commands for LiteLLM CLI.

Provides commands to manage Anthropic Claude Max/Pro OAuth authentication.
"""

import asyncio
import webbrowser
from typing import Optional

import click
from rich.console import Console
from rich.table import Table

from litellm.proxy.auth.anthropic_oauth import (
    AnthropicOAuthManager,
    AnthropicTokenStorage,
)


console = Console()


def print_status_table(status: dict) -> None:
    """Display OAuth token status as a formatted table."""
    table = Table(title="Anthropic OAuth Status")
    table.add_column("Property", style="cyan")
    table.add_column("Value", style="green")

    table.add_row("Has Tokens", "✅ Yes" if status["has_tokens"] else "❌ No")
    table.add_row(
        "Status",
        "✅ Valid" if status["has_tokens"] and not status["is_expired"] else "❌ Expired/Missing",
    )
    if status["has_tokens"]:
        table.add_row("Expires At", status.get("expires_at", "N/A"))
        table.add_row("Time Until Expiry", status.get("time_until_expiry", "N/A"))

    console.print(table)


@click.group(name="anthropic-oauth")
def anthropic_oauth():
    """Manage Anthropic OAuth authentication for Claude Max/Pro subscriptions."""
    pass


@anthropic_oauth.command()
@click.option(
    "--open-browser/--no-open-browser",
    default=True,
    help="Automatically open browser for authentication",
)
def login(open_browser: bool):
    """Start OAuth login flow for Anthropic Claude Max/Pro.

    This requires an active Claude Pro or Claude Max subscription.
    The command will guide you through the OAuth authentication process
    and save your access tokens locally.
    """

    async def _login_flow():
        console.print("\n[bold cyan]Anthropic OAuth Login[/bold cyan]")
        console.print(
            "[yellow]⚠️  This requires an active Claude Pro or Claude Max subscription.[/yellow]\n"
        )

        # Initialize OAuth manager
        oauth_manager = AnthropicOAuthManager()

        # Get authorization URL
        auth_url = oauth_manager.get_authorize_url()

        console.print(f"[cyan]ℹ️  Authorization URL:[/cyan]\n{auth_url}\n")

        # Try to open browser
        if open_browser:
            try:
                console.print("[cyan]ℹ️  Opening browser for authentication...[/cyan]")
                webbrowser.open(auth_url)
            except Exception as e:
                console.print(f"[red]❌ Failed to open browser: {e}[/red]")
                console.print("[cyan]Please manually open the URL above in your browser.[/cyan]")
        else:
            console.print("[cyan]Please open the URL above in your browser.[/cyan]")

        console.print("\n[bold]Instructions:[/bold]")
        console.print("1. Complete the login process in your browser")
        console.print("2. After authorization, you'll be redirected to a callback URL")
        console.print("3. The callback URL will contain an authorization code")
        console.print("4. Copy the FULL authorization code (may be in format 'code#state')")
        console.print("5. Paste it below\n")

        # Get authorization code from user
        try:
            auth_code = click.prompt("Enter authorization code", type=str).strip()
        except (KeyboardInterrupt, click.Abort):
            console.print("\n[yellow]⚠️  Login cancelled by user.[/yellow]")
            return False

        if not auth_code:
            console.print("[red]❌ No authorization code provided.[/red]")
            return False

        # Exchange code for tokens
        try:
            console.print("\n[cyan]ℹ️  Exchanging authorization code for tokens...[/cyan]")
            result = await oauth_manager.exchange_code(auth_code)

            if result["status"] == "success":
                console.print(f"[green]✅ {result['message']}[/green]")
                console.print(
                    f"[green]✅ Tokens saved to: {oauth_manager.storage.token_file}[/green]"
                )

                # Show token status
                status = oauth_manager.get_token_status()
                if status["has_tokens"] and not status["is_expired"]:
                    console.print(
                        f"[cyan]ℹ️  Token expires in: {status['time_until_expiry']}[/cyan]"
                    )

                return True
            else:
                console.print("[red]❌ Token exchange failed.[/red]")
                return False
        except Exception as e:
            console.print(f"[red]❌ Failed to exchange code: {e}[/red]")
            return False

    success = asyncio.run(_login_flow())
    if not success:
        raise click.ClickException("Login failed")


@anthropic_oauth.command()
def status():
    """Check current OAuth token status.

    Displays information about your stored OAuth tokens including
    expiration time and validity status.
    """
    console.print("\n[bold cyan]OAuth Token Status[/bold cyan]\n")

    storage = AnthropicTokenStorage()
    token_status = storage.get_status()

    if not token_status["has_tokens"]:
        console.print("[yellow]⚠️  No tokens found. Please login first.[/yellow]")
        console.print("\nRun: [cyan]litellm-proxy anthropic-oauth login[/cyan]")
        return

    print_status_table(token_status)

    if not token_status["is_expired"]:
        console.print("\n[green]✅ Token is valid and ready to use![/green]")
    else:
        console.print("\n[yellow]⚠️  Token is expired. Run 'refresh' or 'login' again.[/yellow]")


@anthropic_oauth.command()
def refresh():
    """Manually refresh OAuth tokens.

    Uses the refresh token to obtain a new access token.
    This is useful when your access token has expired.
    """

    async def _refresh_flow():
        console.print("\n[bold cyan]Refresh OAuth Token[/bold cyan]\n")

        oauth_manager = AnthropicOAuthManager()

        # Check if we have tokens
        if not oauth_manager.storage.load_tokens():
            console.print("[red]❌ No tokens found. Please login first.[/red]")
            return False

        console.print("[cyan]ℹ️  Refreshing token...[/cyan]")

        try:
            success = await oauth_manager.refresh_tokens()

            if success:
                console.print("[green]✅ Token refreshed successfully![/green]")

                # Show new status
                status = oauth_manager.get_token_status()
                if status["has_tokens"] and not status["is_expired"]:
                    console.print(
                        f"[cyan]ℹ️  Token expires in: {status['time_until_expiry']}[/cyan]"
                    )
                return True
            else:
                console.print("[red]❌ Failed to refresh token. Please login again.[/red]")
                return False
        except Exception as e:
            console.print(f"[red]❌ Failed to refresh token: {e}[/red]")
            return False

    success = asyncio.run(_refresh_flow())
    if not success:
        raise click.ClickException("Token refresh failed")


@anthropic_oauth.command()
def logout():
    """Clear stored OAuth tokens.

    Removes all stored OAuth tokens from your local system.
    You will need to login again to use OAuth authentication.
    """
    console.print("\n[bold cyan]Logout[/bold cyan]\n")

    oauth_manager = AnthropicOAuthManager()
    oauth_manager.clear_tokens()

    console.print("[green]✅ Tokens cleared successfully![/green]")
    console.print("\nTo login again, run: [cyan]litellm-proxy anthropic-oauth login[/cyan]")


@anthropic_oauth.command()
def token():
    """Get and display the current access token.

    Retrieves the current valid access token. If the token is expired,
    it will attempt to refresh it automatically.
    """

    async def _get_token():
        console.print("\n[bold cyan]Get Access Token[/bold cyan]\n")

        oauth_manager = AnthropicOAuthManager()

        try:
            access_token = await oauth_manager.get_valid_token_async()

            if access_token:
                console.print("[green]✅ Access token retrieved successfully![/green]\n")
                console.print(f"[bold]Access Token:[/bold] {access_token}\n")
                console.print("[cyan]Use this token as your API key with:[/cyan]")
                console.print(f"  [dim]ANTHROPIC_API_KEY={access_token}[/dim]\n")
                console.print("[cyan]Or in your code:[/cyan]")
                console.print(f'  [dim]api_key="{access_token}"[/dim]')
                return True
            else:
                console.print(
                    "[red]❌ No valid token available. Please login or refresh.[/red]"
                )
                return False
        except Exception as e:
            console.print(f"[red]❌ Failed to get token: {e}[/red]")
            return False

    success = asyncio.run(_get_token())
    if not success:
        raise click.ClickException("Failed to retrieve token")


# Export the command group
__all__ = ["anthropic_oauth"]
