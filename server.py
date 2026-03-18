from __future__ import annotations

import os
import uuid
from dataclasses import dataclass
from datetime import date
from typing import Any

import httpx
from fastmcp import FastMCP
from pydantic import BaseModel, Field, field_validator


class AuthResponse(BaseModel):
    user_id: str
    access_token: str
    expires_in: int


class BookingRequest(BaseModel):
    user_id: str = Field(..., description="Authenticated user id")
    listing_id: str = Field(..., description="Airbnb listing identifier")
    check_in: date
    check_out: date
    guests: int = Field(..., ge=1, le=16)

    @field_validator("check_out")
    @classmethod
    def check_dates(cls, value: date, info: Any) -> date:
        check_in = info.data.get("check_in")
        if check_in and value <= check_in:
            raise ValueError("check_out must be after check_in")
        return value


class UpdateBookingRequest(BaseModel):
    user_id: str
    booking_id: str
    new_check_in: date | None = None
    new_check_out: date | None = None
    new_guest_count: int | None = Field(default=None, ge=1, le=16)


@dataclass
class Session:
    user_id: str
    access_token: str


class AirbnbAPIClient:
    """Thin client for Airbnb-like operations.

    In this demo, authentication can optionally hit a mock endpoint if
    AIRBNB_TOKEN_URL is provided. Otherwise, it returns a deterministic
    demo token.
    """

    def __init__(self, client_id: str, client_secret: str, token_url: str | None = None) -> None:
        self.client_id = client_id
        self.client_secret = client_secret
        self.token_url = token_url

    async def exchange_auth_code(self, auth_code: str) -> AuthResponse:
        if self.token_url:
            async with httpx.AsyncClient(timeout=15) as client:
                response = await client.post(
                    self.token_url,
                    data={
                        "grant_type": "authorization_code",
                        "code": auth_code,
                        "client_id": self.client_id,
                        "client_secret": self.client_secret,
                    },
                )
                response.raise_for_status()
                data = response.json()
                return AuthResponse(
                    user_id=str(data.get("user_id", f"usr_{uuid.uuid4().hex[:8]}")),
                    access_token=data["access_token"],
                    expires_in=int(data.get("expires_in", 3600)),
                )

        # Demo fallback path.
        return AuthResponse(
            user_id=f"usr_{auth_code[-6:] if len(auth_code) >= 6 else auth_code}",
            access_token=f"airbnb_demo_{uuid.uuid4().hex}",
            expires_in=3600,
        )


mcp = FastMCP("airbnb-booking-assistant")
api_client = AirbnbAPIClient(
    client_id=os.getenv("AIRBNB_CLIENT_ID", "demo-client-id"),
    client_secret=os.getenv("AIRBNB_CLIENT_SECRET", "demo-client-secret"),
    token_url=os.getenv("AIRBNB_TOKEN_URL"),
)

# In-memory stores for demo purposes.
sessions: dict[str, Session] = {}
bookings: dict[str, dict[str, Any]] = {}


def _require_session(user_id: str) -> Session:
    session = sessions.get(user_id)
    if not session:
        raise ValueError("User is not authenticated. Call authenticate_user first.")
    return session


@mcp.tool()
async def authenticate_user(auth_code: str) -> dict[str, Any]:
    """Authenticate a user via auth code exchange and save session token."""
    auth = await api_client.exchange_auth_code(auth_code)
    sessions[auth.user_id] = Session(user_id=auth.user_id, access_token=auth.access_token)
    return {
        "status": "authenticated",
        "user_id": auth.user_id,
        "token_expires_in_seconds": auth.expires_in,
    }


@mcp.tool()
async def book_stay(
    user_id: str,
    listing_id: str,
    check_in: str,
    check_out: str,
    guests: int,
) -> dict[str, Any]:
    """Create a new booking after the user has authenticated."""
    _require_session(user_id)
    request = BookingRequest(
        user_id=user_id,
        listing_id=listing_id,
        check_in=date.fromisoformat(check_in),
        check_out=date.fromisoformat(check_out),
        guests=guests,
    )

    booking_id = f"bkg_{uuid.uuid4().hex[:10]}"
    record = {
        "booking_id": booking_id,
        "user_id": request.user_id,
        "listing_id": request.listing_id,
        "check_in": request.check_in.isoformat(),
        "check_out": request.check_out.isoformat(),
        "guests": request.guests,
        "status": "confirmed",
    }
    bookings[booking_id] = record

    return {"status": "booked", "booking": record}


@mcp.tool()
async def update_booking(
    user_id: str,
    booking_id: str,
    new_check_in: str | None = None,
    new_check_out: str | None = None,
    new_guest_count: int | None = None,
) -> dict[str, Any]:
    """Change booking dates and/or guest count."""
    _require_session(user_id)

    if booking_id not in bookings:
        raise ValueError(f"Booking not found: {booking_id}")

    booking = bookings[booking_id]
    if booking["user_id"] != user_id:
        raise ValueError("User does not own this booking")

    payload = UpdateBookingRequest(
        user_id=user_id,
        booking_id=booking_id,
        new_check_in=date.fromisoformat(new_check_in) if new_check_in else None,
        new_check_out=date.fromisoformat(new_check_out) if new_check_out else None,
        new_guest_count=new_guest_count,
    )

    current_check_in = date.fromisoformat(booking["check_in"])
    current_check_out = date.fromisoformat(booking["check_out"])

    next_check_in = payload.new_check_in or current_check_in
    next_check_out = payload.new_check_out or current_check_out
    if next_check_out <= next_check_in:
        raise ValueError("Updated dates are invalid: check_out must be after check_in")

    booking["check_in"] = next_check_in.isoformat()
    booking["check_out"] = next_check_out.isoformat()
    if payload.new_guest_count is not None:
        booking["guests"] = payload.new_guest_count

    booking["status"] = "updated"
    return {"status": "updated", "booking": booking}


@mcp.tool()
async def cancel_booking(user_id: str, booking_id: str) -> dict[str, Any]:
    """Cancel a booking owned by the authenticated user."""
    _require_session(user_id)

    if booking_id not in bookings:
        raise ValueError(f"Booking not found: {booking_id}")

    booking = bookings[booking_id]
    if booking["user_id"] != user_id:
        raise ValueError("User does not own this booking")

    booking["status"] = "cancelled"
    return {"status": "cancelled", "booking": booking}


if __name__ == "__main__":
    mcp.run()
