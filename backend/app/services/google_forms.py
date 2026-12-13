"""Client for the Google Apps Script bridge that reads the order form's responses.

The bridge (google-forms-bridge/Code.gs) runs under the shop's Google account and
is the only thing that touches the response sheet and Drive. This module calls
it with the shared token and never sees Google credentials.
"""
import httpx

from app.config import settings

TIMEOUT_SECONDS = 60


class GoogleFormsError(Exception):
    def __init__(self, message: str, status_code: int = 502):
        super().__init__(message)
        self.message = message
        self.status_code = status_code


def is_configured() -> bool:
    return bool(settings.GOOGLE_FORMS_SCRIPT_URL and settings.GOOGLE_FORMS_SCRIPT_TOKEN)


def normalize_phone(raw: str) -> str:
    """Digits only, last 10 digits. Matches '+91 98765 43210', '09876543210' and '9876543210'."""
    digits = "".join(ch for ch in raw if ch.isdigit())
    return digits[-10:]


async def _call(params: dict) -> dict:
    if not is_configured():
        raise GoogleFormsError("Google Form lookup is not configured on the server", status_code=503)

    query = {**params, "token": settings.GOOGLE_FORMS_SCRIPT_TOKEN}
    try:
        async with httpx.AsyncClient(timeout=TIMEOUT_SECONDS, follow_redirects=True) as client:
            resp = await client.get(settings.GOOGLE_FORMS_SCRIPT_URL, params=query)
    except httpx.HTTPError as exc:
        raise GoogleFormsError(f"Could not reach the Google Form bridge: {exc}") from exc

    if resp.status_code != 200:
        raise GoogleFormsError(f"Google Form bridge returned HTTP {resp.status_code}")
    try:
        data = resp.json()
    except ValueError as exc:
        raise GoogleFormsError(
            "Google Form bridge did not return JSON. Check the web app access setting and the token."
        ) from exc
    if not isinstance(data, dict):
        raise GoogleFormsError("Google Form bridge returned an unexpected response")
    if "error" in data:
        raise GoogleFormsError(f"Google Form bridge: {data['error']}")
    return data


async def lookup_submissions(phone_digits: str) -> dict:
    """Latest-first list of order-form submissions for a 10-digit phone number."""
    return await _call({"action": "lookup", "phone": phone_digits})


async def lookup_submissions_by_name(text: str) -> dict:
    """Latest-first order-form submissions whose name or company contains the text.
    Needs the bridge script version that supports the `name` search."""
    return await _call({"action": "lookup", "name": text})


async def fetch_artwork(file_id: str) -> dict:
    """Name, MIME type and base64 content of one artwork file from a submission."""
    return await _call({"action": "file", "file_id": file_id})
