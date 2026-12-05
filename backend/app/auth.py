import hmac

from fastapi import Header, HTTPException, status

from app.config import settings


def require_officer(x_officer_passcode: str | None = Header(default=None)) -> None:
    """Require the shared officer passcode on every /officer route.

    Empty configuration is a hard failure (503) rather than an open door, so a
    missing env var can never expose citizen complaints.
    """
    configured = settings.officer_passcode
    if not configured:
        raise HTTPException(
            status_code=status.HTTP_503_SERVICE_UNAVAILABLE,
            detail="Officer access is not configured on the server.",
        )
    if not x_officer_passcode or not hmac.compare_digest(x_officer_passcode, configured):
        raise HTTPException(
            status_code=status.HTTP_401_UNAUTHORIZED,
            detail="Invalid officer passcode.",
            headers={"WWW-Authenticate": "Passcode"},
        )
