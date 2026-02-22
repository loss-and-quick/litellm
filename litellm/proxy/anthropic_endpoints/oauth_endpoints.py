"""
OAuth endpoints for Anthropic Claude Max/Pro authentication.

Provides endpoints for OAuth flow including login, callback, status, and token management.
"""

import webbrowser
from typing import Optional

from fastapi import APIRouter, HTTPException, Request
from pydantic import BaseModel, Field

from litellm._logging import verbose_proxy_logger
from litellm.proxy.auth.anthropic_oauth import get_oauth_manager

router = APIRouter(prefix="/anthropic/auth", tags=["Anthropic OAuth"])


class OAuthLoginResponse(BaseModel):
    """Response from OAuth login initiation."""

    auth_url: str = Field(..., description="URL to visit for OAuth authorization")
    message: str = Field(
        ..., description="Instructions for completing the OAuth flow"
    )


class OAuthExchangeRequest(BaseModel):
    """Request to exchange authorization code for tokens."""

    code: str = Field(..., description="Authorization code from OAuth callback")


class OAuthStatusResponse(BaseModel):
    """Response with current OAuth token status."""

    has_tokens: bool = Field(..., description="Whether tokens exist")
    is_expired: bool = Field(..., description="Whether tokens are expired")
    expires_at: Optional[str] = Field(None, description="Token expiration time (ISO)")
    time_until_expiry: str = Field(..., description="Human-readable time until expiry")
    expires_in_seconds: Optional[int] = Field(
        None, description="Seconds until expiry"
    )


class OAuthSuccessResponse(BaseModel):
    """Generic success response."""

    status: str = Field(..., description="Status of the operation")
    message: str = Field(..., description="Human-readable message")


@router.post(
    "/login",
    response_model=OAuthLoginResponse,
    summary="Start OAuth login flow",
    description="""
    Initiates the OAuth login flow for Anthropic Claude Max/Pro subscription.

    This endpoint:
    1. Generates PKCE challenge
    2. Creates an authorization URL
    3. Optionally opens the URL in a browser

    After visiting the auth URL and logging in to claude.ai, you'll receive an
    authorization code which should be provided to the /auth/exchange endpoint.

    **Note:** This requires an active Claude Pro or Claude Max subscription.
    """,
)
async def start_oauth_login(request: Request, open_browser: bool = True):
    """
    Start the OAuth login flow.

    Args:
        open_browser: Whether to automatically open the auth URL in browser

    Returns:
        Authorization URL and instructions
    """
    try:
        oauth_manager = get_oauth_manager()
        auth_url = oauth_manager.get_authorize_url()

        # Optionally open browser
        if open_browser:
            try:
                webbrowser.open(auth_url)
                verbose_proxy_logger.info(
                    f"Opened Anthropic OAuth authorization URL in browser"
                )
            except Exception as e:
                verbose_proxy_logger.warning(
                    f"Failed to open browser automatically: {e}"
                )

        return OAuthLoginResponse(
            auth_url=auth_url,
            message=(
                "Please visit the auth_url to authorize. "
                "After authorization, you'll receive a code. "
                "Use the /auth/exchange endpoint to exchange it for tokens."
            ),
        )
    except Exception as e:
        verbose_proxy_logger.error(f"Failed to start OAuth login: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to start OAuth login: {str(e)}"
        )


@router.post(
    "/exchange",
    response_model=OAuthSuccessResponse,
    summary="Exchange authorization code for tokens",
    description="""
    Exchanges the authorization code received from the OAuth callback for access tokens.

    The code parameter should contain the full authorization code, which may be in the
    format "code#state" as returned by the Anthropic OAuth callback.

    After successful exchange, tokens are stored securely and can be used for API calls.
    """,
)
async def exchange_code(exchange_request: OAuthExchangeRequest):
    """
    Exchange authorization code for access tokens.

    Args:
        exchange_request: Request containing authorization code

    Returns:
        Success status and message
    """
    try:
        oauth_manager = get_oauth_manager()
        result = await oauth_manager.exchange_code(exchange_request.code)

        return OAuthSuccessResponse(
            status=result["status"], message=result["message"]
        )
    except ValueError as e:
        verbose_proxy_logger.error(f"Invalid OAuth exchange request: {e}")
        raise HTTPException(status_code=400, detail=str(e))
    except Exception as e:
        verbose_proxy_logger.error(f"Failed to exchange OAuth code: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to exchange code: {str(e)}"
        )


@router.get(
    "/status",
    response_model=OAuthStatusResponse,
    summary="Get OAuth token status",
    description="""
    Returns the current status of stored OAuth tokens.

    This endpoint provides information about:
    - Whether tokens exist
    - Whether they are expired
    - When they expire
    - How much time until expiry

    **Note:** This does not expose the actual token values for security.
    """,
)
async def get_token_status():
    """
    Get current OAuth token status.

    Returns:
        Token status information
    """
    try:
        oauth_manager = get_oauth_manager()
        status = oauth_manager.get_token_status()

        return OAuthStatusResponse(**status)
    except Exception as e:
        verbose_proxy_logger.error(f"Failed to get OAuth status: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to get token status: {str(e)}"
        )


@router.post(
    "/refresh",
    response_model=OAuthSuccessResponse,
    summary="Manually refresh OAuth tokens",
    description="""
    Manually triggers a refresh of the OAuth tokens using the stored refresh token.

    **Note:** Tokens are automatically refreshed when needed, so this endpoint is
    typically only needed for testing or forcing an immediate refresh.
    """,
)
async def refresh_tokens():
    """
    Manually refresh OAuth tokens.

    Returns:
        Success status and message
    """
    try:
        oauth_manager = get_oauth_manager()
        success = await oauth_manager.refresh_tokens()

        if success:
            return OAuthSuccessResponse(
                status="success", message="Tokens refreshed successfully"
            )
        else:
            raise HTTPException(
                status_code=401,
                detail="Failed to refresh tokens. Please re-authenticate.",
            )
    except HTTPException:
        raise
    except Exception as e:
        verbose_proxy_logger.error(f"Failed to refresh OAuth tokens: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to refresh tokens: {str(e)}"
        )


@router.post(
    "/logout",
    response_model=OAuthSuccessResponse,
    summary="Clear OAuth tokens",
    description="""
    Clears all stored OAuth tokens and PKCE data.

    After calling this endpoint, you'll need to re-authenticate using the
    /auth/login flow to use Anthropic OAuth again.
    """,
)
async def logout():
    """
    Clear all stored OAuth tokens.

    Returns:
        Success status and message
    """
    try:
        oauth_manager = get_oauth_manager()
        oauth_manager.clear_tokens()

        return OAuthSuccessResponse(
            status="success", message="Tokens cleared successfully"
        )
    except Exception as e:
        verbose_proxy_logger.error(f"Failed to clear OAuth tokens: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to clear tokens: {str(e)}"
        )


@router.get(
    "/token",
    summary="Get current access token",
    description="""
    **Internal/Testing endpoint** - Returns the current valid access token.

    This endpoint automatically refreshes the token if it's expired.

    **Security Warning:** This endpoint exposes the raw token. In production,
    consider restricting access to this endpoint or removing it entirely.
    """,
)
async def get_current_token():
    """
    Get current valid access token (for testing/debugging).

    Returns:
        Dict with access token or error
    """
    try:
        oauth_manager = get_oauth_manager()
        token = await oauth_manager.get_valid_token_async()

        if token:
            return {"access_token": token, "token_type": "Bearer"}
        else:
            raise HTTPException(
                status_code=401,
                detail="No valid token available. Please authenticate first.",
            )
    except HTTPException:
        raise
    except Exception as e:
        verbose_proxy_logger.error(f"Failed to get current token: {e}")
        raise HTTPException(
            status_code=500, detail=f"Failed to get token: {str(e)}"
        )
