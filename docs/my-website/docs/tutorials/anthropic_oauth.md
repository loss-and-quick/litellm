import Tabs from '@theme/Tabs';
import TabItem from '@theme/TabItem';

# Anthropic OAuth Authentication

Authenticate with Anthropic Claude using OAuth to leverage your Claude Max or Claude Pro subscription through LiteLLM Gateway.

## Overview

Anthropic OAuth authentication allows you to use your Claude Max or Claude Pro subscription with LiteLLM instead of direct API keys. This enables:

- **Subscription-based access** — Use your Claude Max/Pro subscription instead of pay-per-token API billing
- **Cost attribution** — Track usage per user, team, or virtual key through LiteLLM
- **Centralized controls** — Apply budgets, rate limits, and guardrails to OAuth-authenticated requests
- **Seamless integration** — Automatically use OAuth tokens without manual configuration

### When to Use OAuth vs API Keys

| Feature | OAuth (Max/Pro) | API Keys |
|---------|-----------------|----------|
| Billing | Subscription-based | Pay-per-token |
| Best for | Claude Code users with Max/Pro | Server applications, production APIs |
| Rate limits | Subscription tier limits | API tier limits |
| Setup complexity | Requires browser flow | Simple environment variable |

## Quick Start

### Method 1: CLI (Recommended)

The fastest way to get started is using the LiteLLM CLI:

```bash
# Step 1: Install LiteLLM with proxy support
pip install 'litellm[proxy]'

# Step 2: Start OAuth login flow
litellm-proxy anthropic-oauth login

# Step 3: Follow browser instructions
# The CLI will open your browser to authenticate with claude.ai
# After authorization, paste the code back into the terminal

# Step 4: Verify token status
litellm-proxy anthropic-oauth status
```

### Method 2: HTTP Endpoints

For programmatic integration or server deployments:

<Tabs>
<TabItem value="python" label="Python">

```python
import httpx
import webbrowser

# Start OAuth flow
oauth_manager_url = "http://localhost:4000/anthropic/oauth"

# Step 1: Get authorization URL
response = httpx.get(f"{oauth_manager_url}/authorize")
auth_data = response.json()
auth_url = auth_data["authorize_url"]

# Step 2: Open browser for user authentication
webbrowser.open(auth_url)

# Step 3: User completes auth and gets code
auth_code = input("Enter the authorization code: ")

# Step 4: Exchange code for tokens
token_response = httpx.post(
    f"{oauth_manager_url}/callback",
    json={"code": auth_code}
)
result = token_response.json()

if result["status"] == "success":
    print(f"✅ Authentication successful!")
    print(f"Token saved to: {result['token_file']}")
```

</TabItem>

<TabItem value="curl" label="cURL">

```bash
# Step 1: Get authorization URL
curl http://localhost:4000/anthropic/oauth/authorize

# Returns: {"authorize_url": "https://accounts.anthropic.com/oauth/authorize?..."}

# Step 2: Open the URL in browser and complete authentication

# Step 3: Exchange authorization code for tokens
curl -X POST http://localhost:4000/anthropic/oauth/callback \
  -H "Content-Type: application/json" \
  -d '{"code": "your-auth-code-here"}'

# Returns: {"status": "success", "message": "...", "token_file": "..."}
```

</TabItem>

<TabItem value="nodejs" label="Node.js">

```javascript
import fetch from 'node-fetch';
import open from 'open';

const oauthBaseUrl = 'http://localhost:4000/anthropic/oauth';

// Step 1: Get authorization URL
const authResponse = await fetch(`${oauthBaseUrl}/authorize`);
const { authorize_url } = await authResponse.json();

// Step 2: Open browser for authentication
await open(authorize_url);

// Step 3: Get code from user
const authCode = await getUserInput('Enter authorization code: ');

// Step 4: Exchange code for tokens
const tokenResponse = await fetch(`${oauthBaseUrl}/callback`, {
  method: 'POST',
  headers: { 'Content-Type': 'application/json' },
  body: JSON.stringify({ code: authCode })
});

const result = await tokenResponse.json();
console.log(result.status === 'success' ? '✅ Success!' : '❌ Failed');
```

</TabItem>
</Tabs>

## CLI Usage

### Available Commands

```bash
# Login with OAuth
litellm-proxy anthropic-oauth login
litellm-proxy anthropic-oauth login --no-open-browser  # Skip auto-browser open

# Check token status
litellm-proxy anthropic-oauth status

# Manually refresh tokens
litellm-proxy anthropic-oauth refresh

# Get current access token
litellm-proxy anthropic-oauth token

# Logout (clear tokens)
litellm-proxy anthropic-oauth logout
```

### Command Details

#### `login`

Starts the OAuth authentication flow. Opens your browser to claude.ai for authentication, then exchanges the authorization code for access and refresh tokens.

**Options:**
- `--open-browser` / `--no-open-browser` — Control automatic browser opening (default: open)

**Example:**
```bash
$ litellm-proxy anthropic-oauth login

Anthropic OAuth Login
⚠️  This requires an active Claude Pro or Claude Max subscription.

ℹ️  Authorization URL:
https://accounts.anthropic.com/oauth/authorize?...

ℹ️  Opening browser for authentication...

Instructions:
1. Complete the login process in your browser
2. After authorization, you'll be redirected to a callback URL
3. The callback URL will contain an authorization code
4. Copy the FULL authorization code (may be in format 'code#state')
5. Paste it below

Enter authorization code: ***

ℹ️  Exchanging authorization code for tokens...
✅ Successfully authenticated with Anthropic
✅ Tokens saved to: /home/user/.litellm/anthropic_oauth_token.json
ℹ️  Token expires in: 29 days, 23:59:45
```

#### `status`

Shows the current status of your stored OAuth tokens.

**Example:**
```bash
$ litellm-proxy anthropic-oauth status

OAuth Token Status

┏━━━━━━━━━━━━━━━━━━━┳━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┓
┃ Property          ┃ Value                        ┃
┡━━━━━━━━━━━━━━━━━━━╇━━━━━━━━━━━━━━━━━━━━━━━━━━━━━━┩
│ Has Tokens        │ ✅ Yes                       │
│ Status            │ ✅ Valid                     │
│ Expires At        │ 2026-03-24 15:30:00          │
│ Time Until Expiry │ 29 days, 23:59:45            │
└───────────────────┴──────────────────────────────┘

✅ Token is valid and ready to use!
```

#### `refresh`

Manually refreshes your OAuth tokens using the refresh token. This is useful if your access token has expired.

**Example:**
```bash
$ litellm-proxy anthropic-oauth refresh

Refresh OAuth Token

ℹ️  Refreshing token...
✅ Token refreshed successfully!
ℹ️  Token expires in: 29 days, 23:59:59
```

#### `token`

Retrieves and displays your current access token. If expired, it will attempt to refresh automatically.

**Example:**
```bash
$ litellm-proxy anthropic-oauth token

Get Access Token

✅ Access token retrieved successfully!

Access Token: sk-ant-oat-xxxxxxxxxxxxxxxxxx

Use this token as your API key with:
  ANTHROPIC_API_KEY=sk-ant-oat-xxxxxxxxxxxxxxxxxx

Or in your code:
  api_key="sk-ant-oat-xxxxxxxxxxxxxxxxxx"
```

#### `logout`

Clears all stored OAuth tokens from your system.

**Example:**
```bash
$ litellm-proxy anthropic-oauth logout

Logout

✅ Tokens cleared successfully!

To login again, run: litellm-proxy anthropic-oauth login
```

## HTTP Endpoints

LiteLLM Proxy provides HTTP endpoints for OAuth management, useful for programmatic integration.

### Base URL

All endpoints are prefixed with `/anthropic/oauth`:

```
http://localhost:4000/anthropic/oauth
```

### Endpoints Reference

#### `GET /anthropic/oauth/authorize`

Get the OAuth authorization URL.

**Response:**
```json
{
  "authorize_url": "https://accounts.anthropic.com/oauth/authorize?client_id=...&redirect_uri=...&response_type=code&scope=...&state=...&code_challenge=...&code_challenge_method=S256"
}
```

#### `POST /anthropic/oauth/callback`

Exchange authorization code for access tokens.

**Request:**
```json
{
  "code": "auth-code-from-redirect"
}
```

**Response (Success):**
```json
{
  "status": "success",
  "message": "Successfully authenticated with Anthropic",
  "token_file": "/home/user/.litellm/anthropic_oauth_token.json"
}
```

**Response (Error):**
```json
{
  "status": "error",
  "message": "Failed to exchange authorization code: Invalid code"
}
```

#### `GET /anthropic/oauth/status`

Check current token status.

**Response:**
```json
{
  "has_tokens": true,
  "is_expired": false,
  "expires_at": "2026-03-24 15:30:00",
  "time_until_expiry": "29 days, 23:59:45"
}
```

#### `POST /anthropic/oauth/refresh`

Manually refresh the access token.

**Response:**
```json
{
  "status": "success",
  "message": "Token refreshed successfully"
}
```

#### `POST /anthropic/oauth/logout`

Clear stored tokens.

**Response:**
```json
{
  "status": "success",
  "message": "Tokens cleared successfully"
}
```

#### `GET /anthropic/oauth/token`

Get the current access token.

**Response:**
```json
{
  "access_token": "sk-ant-oat-xxxxxxxxxxxxxxxxxx"
}
```

## Integration with LiteLLM Proxy

### Automatic Token Usage

Once you've authenticated via OAuth, LiteLLM automatically uses your OAuth tokens for Anthropic requests. No additional configuration needed!

**Priority order for Anthropic authentication:**
1. Explicit `api_key` parameter in request
2. `ANTHROPIC_API_KEY` environment variable
3. **OAuth token from storage** (if valid)
4. `litellm.anthropic_key` global variable

### Example: Automatic OAuth Usage

<Tabs>
<TabItem value="sdk" label="Python SDK">

```python
import litellm

# No api_key needed - OAuth token used automatically!
response = litellm.completion(
    model="anthropic/claude-sonnet-4-0",
    messages=[{"role": "user", "content": "Hello!"}]
)

print(response.choices[0].message.content)
```

</TabItem>

<TabItem value="proxy" label="Proxy API">

```python
import httpx

response = httpx.post(
    "http://localhost:4000/v1/chat/completions",
    headers={"Content-Type": "application/json"},
    json={
        "model": "claude-sonnet-4-0",
        "messages": [{"role": "user", "content": "Hello!"}]
    }
)

print(response.json()["choices"][0]["message"]["content"])
```

</TabItem>

<TabItem value="openai" label="OpenAI SDK">

```python
from openai import OpenAI

client = OpenAI(
    base_url="http://localhost:4000",
    api_key="anything"  # Proxy handles OAuth automatically
)

response = client.chat.completions.create(
    model="claude-sonnet-4-0",
    messages=[{"role": "user", "content": "Hello!"}]
)

print(response.choices[0].message.content)
```

</TabItem>
</Tabs>

### Configuration with Virtual Keys

Combine OAuth with LiteLLM's virtual keys for advanced tracking and controls:

```yaml
# config.yaml
model_list:
  - model_name: claude-sonnet-4
    litellm_params:
      model: anthropic/claude-sonnet-4-0
      # No api_key - OAuth token used automatically via auto-injection

litellm_settings:
  master_key: os.environ/LITELLM_MASTER_KEY
```

:::info No `forward_client_headers_to_llm_api` needed!

CLI OAuth does **not require** `forward_client_headers_to_llm_api: true` because:
- Tokens are stored locally and auto-injected as `api_key` parameter
- This setting is only needed for Claude Code Max subscription (client-side OAuth tokens in headers)

:::


Create a virtual key for tracking:

```bash
curl -X POST http://localhost:4000/key/generate \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY" \
  -H "Content-Type: application/json" \
  -d '{
    "models": ["claude-sonnet-4"],
    "max_budget": 100,
    "budget_duration": "1mo"
  }'
```

### Budget Tracking

Track OAuth-authenticated usage per virtual key:

```bash
# View spend for a specific key
curl http://localhost:4000/key/info?key=sk-1234 \
  -H "Authorization: Bearer $LITELLM_MASTER_KEY"
```

Response includes OAuth usage:
```json
{
  "key": "sk-1234",
  "spend": 45.32,
  "max_budget": 100,
  "budget_duration": "1mo",
  "models": ["claude-sonnet-4"]
}
```

## Advanced Usage

### Programmatic Token Management

For applications that need direct token access:

```python
from litellm.proxy.auth.anthropic_oauth import (
    AnthropicOAuthManager,
    AnthropicTokenStorage
)

# Initialize manager
oauth_manager = AnthropicOAuthManager()

# Get authorization URL
auth_url = oauth_manager.get_authorize_url()

# Exchange code for tokens (async)
import asyncio
result = asyncio.run(oauth_manager.exchange_code("auth-code"))

# Get valid token (auto-refreshes if needed)
token = asyncio.run(oauth_manager.get_valid_token_async())

# Check status
status = oauth_manager.get_token_status()
print(f"Token expires in: {status['time_until_expiry']}")

# Manual refresh
success = asyncio.run(oauth_manager.refresh_tokens())

# Clear tokens
oauth_manager.clear_tokens()
```

### Custom Token Storage Location

By default, tokens are stored in `~/.litellm/anthropic_oauth_token.json`. To use a custom location:

```python
from litellm.proxy.auth.anthropic_token_storage import AnthropicTokenStorage

# Custom storage location
storage = AnthropicTokenStorage(
    token_file="/custom/path/tokens.json"
)

# Check if token exists and is valid
if not storage.is_token_expired():
    token = storage.get_access_token()
    print(f"Using token: {token}")
```

### Multiple Accounts

To manage multiple Anthropic accounts, use different token files:

```python
# Account 1
oauth_1 = AnthropicOAuthManager(
    storage=AnthropicTokenStorage(
        token_file="~/.litellm/account1_tokens.json"
    )
)

# Account 2
oauth_2 = AnthropicOAuthManager(
    storage=AnthropicTokenStorage(
        token_file="~/.litellm/account2_tokens.json"
    )
)
```

## Troubleshooting

### "No tokens found. Please login first."

**Cause:** You haven't completed the OAuth login flow.

**Solution:**
```bash
litellm-proxy anthropic-oauth login
```

### "Token is expired. Run 'refresh' or 'login' again."

**Cause:** Your access token has expired (typically after 30 days).

**Solution:**
```bash
# Try refreshing first
litellm-proxy anthropic-oauth refresh

# If refresh fails, login again
litellm-proxy anthropic-oauth login
```

### "Failed to exchange authorization code"

**Causes:**
- Invalid or expired authorization code
- Code was already used
- Network connectivity issues

**Solution:**
1. Get a fresh authorization code by starting the login flow again
2. Ensure you copy the complete code (including any `#state` portion)
3. Paste the code immediately after receiving it

### "This requires an active Claude Pro or Claude Max subscription"

**Cause:** OAuth authentication is only available for Claude Max and Claude Pro subscribers.

**Solution:**
- Upgrade to Claude Max or Claude Pro at [claude.ai](https://claude.ai)
- Alternatively, use API keys instead of OAuth

### Browser doesn't open automatically

**Cause:** Browser auto-open feature may be blocked or unavailable.

**Solution:**
```bash
# Use --no-open-browser flag and manually open the URL
litellm-proxy anthropic-oauth login --no-open-browser

# Copy the displayed URL and open it in your browser
```

### Tokens not being used automatically

**Cause:** Environment variable or explicit API key is taking precedence.

**Solution:**
1. Remove `ANTHROPIC_API_KEY` environment variable
2. Don't pass explicit `api_key` parameter
3. Verify tokens exist: `litellm-proxy anthropic-oauth status`

### Permission denied when saving tokens

**Cause:** Insufficient permissions to write to `~/.litellm/` directory.

**Solution:**
```bash
# Create directory with proper permissions
mkdir -p ~/.litellm
chmod 700 ~/.litellm
```

## Security Considerations

### Token Storage

- Tokens are stored in `~/.litellm/anthropic_oauth_token.json`
- File permissions are set to `0o600` (readable/writable only by owner)
- Never commit token files to version control
- Add `*.json` to `.gitignore` in `~/.litellm/`

### Token Lifecycle

- Access tokens expire after 30 days
- Refresh tokens are used to obtain new access tokens
- Tokens are automatically refreshed when needed
- Manual refresh available via `litellm-proxy anthropic-oauth refresh`

### Best Practices

1. **Never share tokens:** OAuth tokens are personal credentials
2. **Use virtual keys:** Create virtual keys for team members instead of sharing OAuth tokens
3. **Set budgets:** Apply spending limits to virtual keys
4. **Monitor usage:** Regularly check spend via `/key/info` endpoint
5. **Rotate tokens:** Re-authenticate periodically for security

## Related Resources

- [Anthropic OAuth Documentation](https://docs.anthropic.com/en/api/oauth)
- [Using Claude Code Max Subscription](./claude_code_max_subscription.md)
- [Anthropic Provider Documentation](../providers/anthropic.md)
- [LiteLLM Proxy CLI Reference](../proxy/cli.md)

## Need Help?

- **Issues:** [GitHub Issues](https://github.com/BerriAI/litellm/issues)
- **Discussions:** [GitHub Discussions](https://github.com/BerriAI/litellm/discussions)
- **Documentation:** [LiteLLM Docs](https://docs.litellm.ai)
