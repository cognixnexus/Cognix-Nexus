"""Google Drive OAuth and export boundary."""
from __future__ import annotations

import base64
import hashlib
import hmac
import os
import time
from dataclasses import dataclass

from app.services.google_drive_package import build_file_contents

# Exports target an owner-supplied existing root folder ID. drive.file does not
# guarantee access to an arbitrary pre-existing folder that this app did not create
# or that the user did not explicitly open with the app. The Drive API needs the
# full Drive scope for this server-side root-folder workflow; re-consent is required.
SCOPES = ["https://www.googleapis.com/auth/drive"]

@dataclass
class ExportPackage:
    source_id: str
    folder: str
    files: tuple[str, ...]

def build_export_package(source_id: str, date: str) -> ExportPackage:
    return ExportPackage(source_id, f"/cognix-nexus/{date}/{source_id}/", ("source.json", "original-reference.txt", "summary.md", "myanmar-summary.md", "claims.json", "review.json"))

def _env_first(*names: str) -> str:
    """Return the first non-empty stripped environment variable among aliases."""
    for name in names:
        value = os.getenv(name, "").strip()
        if value:
            return value
    return ""


def oauth_client_configured() -> bool:
    """Return True when Google OAuth client credentials and redirect URI are present."""
    return bool(
        _env_first("GOOGLE_CLIENT_ID", "GOOGLE_DRIVE_CLIENT_ID")
        and _env_first("GOOGLE_CLIENT_SECRET", "GOOGLE_DRIVE_CLIENT_SECRET")
        and _env_first("GOOGLE_REDIRECT_URI", "GOOGLE_DRIVE_REDIRECT_URI")
    )


def google_configured() -> bool:
    return bool(
        oauth_client_configured()
        and _env_first("GOOGLE_REFRESH_TOKEN", "GOOGLE_DRIVE_REFRESH_TOKEN")
    )


def google_oauth_summary() -> dict[str, object]:
    """Return non-secret Google Drive configuration metadata."""
    return {
        "oauth_client_configured": oauth_client_configured(),
        "refresh_token_configured": bool(_env_first("GOOGLE_REFRESH_TOKEN", "GOOGLE_DRIVE_REFRESH_TOKEN")),
        "redirect_uri": _env_first("GOOGLE_REDIRECT_URI", "GOOGLE_DRIVE_REDIRECT_URI") or None,
        "drive_provider": os.getenv("COGNIX_DRIVE_PROVIDER", "mock").strip().lower(),
        "root_folder_id_configured": bool(os.getenv("GOOGLE_DRIVE_ROOT_FOLDER_ID", "").strip()),
    }


def check_refresh_token_health() -> dict[str, object]:
    """Verify the configured refresh token with Google without returning credentials."""
    client_id = _env_first("GOOGLE_CLIENT_ID", "GOOGLE_DRIVE_CLIENT_ID")
    client_secret = _env_first("GOOGLE_CLIENT_SECRET", "GOOGLE_DRIVE_CLIENT_SECRET")
    refresh_token = _env_first("GOOGLE_REFRESH_TOKEN", "GOOGLE_DRIVE_REFRESH_TOKEN")
    if not (client_id and client_secret and refresh_token):
        return {"configured": False, "valid": False, "error": "missing_credentials"}
    import httpx
    try:
        resp = httpx.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": client_id,
                "client_secret": client_secret,
                "refresh_token": refresh_token,
                "grant_type": "refresh_token",
            },
            timeout=8.0,
        )
        if resp.status_code == 200:
            return {"configured": True, "valid": True, "error": None}
        payload = resp.json() if resp.headers.get("content-type", "").startswith("application/json") else {}
        return {
            "configured": True,
            "valid": False,
            "status_code": resp.status_code,
            "error": str(payload.get("error") or f"http_{resp.status_code}"),
        }
    except Exception as exc:
        return {"configured": True, "valid": False, "error": type(exc).__name__}


def _oauth_state() -> str:
    issued_at = str(int(time.time()))
    secret = _env_first("GOOGLE_CLIENT_SECRET", "GOOGLE_DRIVE_CLIENT_SECRET").encode("utf-8")
    if not secret:
        raise RuntimeError("GOOGLE_CLIENT_SECRET is required")
    signature = hmac.digest(secret, issued_at.encode("ascii"), "sha256").hex()
    return base64.urlsafe_b64encode(f"{issued_at}.{signature}".encode("ascii")).decode("ascii").rstrip("=")


def verify_oauth_state(state: str, max_age_seconds: int = 600) -> bool:
    try:
        raw = base64.urlsafe_b64decode(state + "=" * (-len(state) % 4)).decode("ascii")
        issued_at, signature = raw.split(".", 1)
        issued = int(issued_at)
    except (ValueError, TypeError, UnicodeError):
        return False
    if abs(int(time.time()) - issued) > max_age_seconds:
        return False
    secret = _env_first("GOOGLE_CLIENT_SECRET", "GOOGLE_DRIVE_CLIENT_SECRET").encode("utf-8")
    expected = hmac.digest(secret, issued_at.encode("ascii"), "sha256").hex()
    return bool(secret) and hmac.compare_digest(signature, expected)


def authorization_url() -> str:
    from urllib.parse import urlencode

    client_id = _env_first("GOOGLE_CLIENT_ID", "GOOGLE_DRIVE_CLIENT_ID")
    client_secret = _env_first("GOOGLE_CLIENT_SECRET", "GOOGLE_DRIVE_CLIENT_SECRET")
    redirect_uri = _env_first("GOOGLE_REDIRECT_URI", "GOOGLE_DRIVE_REDIRECT_URI")
    if not (client_id and client_secret and redirect_uri):
        raise RuntimeError("GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, and GOOGLE_REDIRECT_URI are required")
    params = {
        "client_id": client_id,
        "redirect_uri": redirect_uri,
        "response_type": "code",
        "scope": " ".join(SCOPES),
        "access_type": "offline",
        "prompt": "consent",
        "include_granted_scopes": "true",
        "state": _oauth_state(),
    }
    return "https://accounts.google.com/o/oauth2/v2/auth?" + urlencode(params)


def exchange_code(code: str) -> dict[str, str]:
    import httpx

    client_id = _env_first("GOOGLE_CLIENT_ID", "GOOGLE_DRIVE_CLIENT_ID")
    client_secret = _env_first("GOOGLE_CLIENT_SECRET", "GOOGLE_DRIVE_CLIENT_SECRET")
    redirect_uri = _env_first("GOOGLE_REDIRECT_URI", "GOOGLE_DRIVE_REDIRECT_URI")
    if not (client_id and client_secret and redirect_uri):
        raise RuntimeError("GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, and GOOGLE_REDIRECT_URI are required")
    resp = httpx.post(
        "https://oauth2.googleapis.com/token",
        data={
            "code": code,
            "client_id": client_id,
            "client_secret": client_secret,
            "redirect_uri": redirect_uri,
            "grant_type": "authorization_code",
        },
        timeout=20.0,
    )
    if resp.status_code >= 400:
        err_code = "token_exchange_failed"
        try:
            err_code = str(resp.json().get("error") or err_code)
        except Exception:
            pass
        raise RuntimeError(f"Google OAuth token exchange failed: {err_code}")
    payload = resp.json()
    refresh_token = str(payload.get("refresh_token") or "").strip()
    if not refresh_token:
        raise RuntimeError("Google did not return a refresh token; revoke consent and authorize again")
    return {"refresh_token": refresh_token, "scopes": str(payload.get("scope") or " ".join(SCOPES))}

def upload_export(source: dict, package: ExportPackage) -> str:
    provider = os.getenv("COGNIX_DRIVE_PROVIDER", "mock").strip().lower()
    if provider == "mock":
        return f"mock-drive://cognix-nexus/{source['id']}"
    if provider != "google" or not google_configured():
        raise RuntimeError("Google Drive OAuth is not configured")
    from google.oauth2.credentials import Credentials
    from googleapiclient.discovery import build
    from googleapiclient.http import MediaInMemoryUpload
    credentials = Credentials(token=None, refresh_token=_env_first("GOOGLE_REFRESH_TOKEN", "GOOGLE_DRIVE_REFRESH_TOKEN"), token_uri="https://oauth2.googleapis.com/token", client_id=_env_first("GOOGLE_CLIENT_ID", "GOOGLE_DRIVE_CLIENT_ID"), client_secret=_env_first("GOOGLE_CLIENT_SECRET", "GOOGLE_DRIVE_CLIENT_SECRET"))
    service = build("drive", "v3", credentials=credentials, cache_discovery=False)
    root_id = os.getenv("GOOGLE_DRIVE_ROOT_FOLDER_ID", "").strip() or None
    folder_id = _find_or_create_folder(service, source["id"], root_id)
    # Every export object is upserted by name within the same folder, making
    # retries idempotent even after a worker crash between files.
    for name, (content, mime_type) in build_file_contents(source).items():
        metadata = {"name": name, "parents": [folder_id]}
        media = MediaInMemoryUpload(content.encode("utf-8"), mimetype=mime_type, resumable=False)
        safe_name = name.replace("'", "\\'")
        found = service.files().list(q=f"name = '{safe_name}' and '{folder_id}' in parents and trashed = false", fields="files(id)", pageSize=1).execute().get("files", [])
        if found:
            service.files().update(fileId=found[0]["id"], media_body=media).execute()
        else:
            service.files().create(body=metadata, media_body=media, fields="id").execute()
    return f"gdrive://folder/{folder_id}"

def _find_or_create_folder(service, name: str, parent_id: str | None) -> str:
    escaped = name.replace("'", "\\'")
    query = f"name = '{escaped}' and mimeType = 'application/vnd.google-apps.folder' and trashed = false"
    if parent_id:
        query += f" and '{parent_id}' in parents"
    found = service.files().list(q=query, fields="files(id)", pageSize=1).execute().get("files", [])
    if found:
        return found[0]["id"]
    body = {"name": name, "mimeType": "application/vnd.google-apps.folder"}
    if parent_id:
        body["parents"] = [parent_id]
    return service.files().create(body=body, fields="id").execute()["id"]
