from fastapi import Header, HTTPException
from google.auth.transport import requests
from google.oauth2 import id_token

from backend.app.config import get_settings


def current_user(authorization: str = Header(default="")) -> str:
    audience = get_settings().google_client_id
    if not audience:
        raise HTTPException(503, "Authentication is not configured")
    if not authorization.startswith("Bearer "):
        raise HTTPException(401, "A Google ID token is required")
    try:
        claims = id_token.verify_oauth2_token(authorization[7:], requests.Request(), audience=audience)
        if not claims.get("email_verified") or not claims.get("sub"):
            raise ValueError("Unverified identity")
        return claims["sub"]
    except ValueError:
        raise HTTPException(401, "Invalid or expired identity token") from None