# Airbnb Booking MCP Server (FastMCP)

This project provides a **basic MCP server** built with **FastMCP** that demonstrates an AI assistant workflow for:

1. Authenticating a user on behalf of Airbnb APIs.
2. Booking a stay.
3. Updating/changing an existing booking.
4. Canceling a booking.

> ⚠️ **Important:** Airbnb does not provide a public booking API for arbitrary third-party apps in the same way as this demo. This implementation is intentionally a learning scaffold with a replaceable `AirbnbAPIClient`.

## Quick start

```bash
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
python server.py
```

## How it works

- `authenticate_user(auth_code)`
  - Exchanges an authorization code for an access token (mocked endpoint in this demo).
- `book_stay(...)`
  - Creates a booking record after authentication.
- `update_booking(...)`
  - Changes dates and guest count for an existing booking.
- `cancel_booking(...)`
  - Cancels an existing booking.

The server maintains in-memory booking/session state for simplicity.

## Integrating with real APIs

To connect real provider APIs later, replace methods in `AirbnbAPIClient` with actual HTTP endpoints and schemas, then add persistent storage + robust OAuth token handling.
