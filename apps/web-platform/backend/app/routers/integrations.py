import html
import os

from fastapi import APIRouter, HTTPException
from fastapi.responses import HTMLResponse, RedirectResponse

from app.services.google_drive import (
    authorization_url,
    check_refresh_token_health,
    exchange_code,
    google_configured,
    google_oauth_summary,
    oauth_client_configured,
    verify_oauth_state,
)
from app.services.object_storage import b2_storage, cloudinary_storage, r2_storage, supabase_storage

router = APIRouter(prefix="/integrations", tags=["integrations"])


@router.get("/google-drive/status")
def drive_status(verify: bool = False) -> dict:
    """Return non-secret Google Drive configuration and optional token validity."""
    summary = google_oauth_summary()
    if verify:
        summary["token_health"] = check_refresh_token_health()
    return summary


@router.get("/google-drive/authorize")
def authorize(force: bool = False, redirect: bool = False):
    if google_configured() and not force:
        return {
            "status": "configured",
            "message": "Google Drive credentials are already configured. Pass ?force=true to re-consent.",
        }
    if not oauth_client_configured():
        raise HTTPException(
            status_code=503,
            detail={
                "code": "GOOGLE_OAUTH_NOT_CONFIGURED",
                "message": "GOOGLE_CLIENT_ID, GOOGLE_CLIENT_SECRET, and GOOGLE_REDIRECT_URI are required",
            },
        )
    try:
        url = authorization_url()
    except Exception as exc:
        raise HTTPException(status_code=503, detail={"code": "GOOGLE_OAUTH_NOT_CONFIGURED", "message": str(exc)}) from exc
    if redirect:
        return RedirectResponse(url=url, status_code=302)
    return {"authorization_url": url, "redirect_uri": google_oauth_summary()["redirect_uri"]}


@router.get("/google-drive/callback", response_class=HTMLResponse)
def callback(code: str, state: str) -> HTMLResponse:
    if not verify_oauth_state(state):
        raise HTTPException(status_code=400, detail={"code": "GOOGLE_OAUTH_STATE_INVALID", "message": "OAuth state is invalid or expired"})
    try:
        result = exchange_code(code)
    except Exception as exc:
        raise HTTPException(status_code=502, detail={"code": "GOOGLE_OAUTH_FAILED", "message": type(exc).__name__}) from exc
    token = result["refresh_token"]
    body = (
        "<h2>Cognix Core Google Drive authorization complete</h2>"
        "<p>Copy the refresh token below into server secrets "
        "<code>GOOGLE_REFRESH_TOKEN</code> and <code>GOOGLE_DRIVE_REFRESH_TOKEN</code>. Do not commit or share it.</p>"
        f"<textarea readonly rows='6' cols='100'>{html.escape(token)}</textarea>"
    )
    return HTMLResponse(content=body, headers={"Cache-Control": "no-store"})


@router.get("/storage/status")
def storage_status() -> dict:
    return {
        "book_storage_provider": os.getenv("COGNIX_BOOK_STORAGE_PROVIDER", "local").strip().lower(),
        "media_storage_provider": os.getenv("COGNIX_MEDIA_STORAGE_PROVIDER", "local").strip().lower(),
        "cloudinary_configured": cloudinary_storage().configured,
        "b2_configured": b2_storage().configured,
        "supabase_storage_configured": supabase_storage().configured,
        "r2_configured": r2_storage().configured,
        "google_drive_configured": google_configured(),
        "roles": {
            "research_images_covers_thumbnails": "cloudinary",
            "small_pdfs_notes_summaries": "supabase_storage",
            "large_pdfs_epubs_research_papers": "backblaze_b2",
            "export_packages_backups": "google_drive",
        },
        "book_large_file_threshold_bytes": int(os.getenv("COGNIX_B2_LARGE_FILE_THRESHOLD_BYTES", str(50 * 1024 * 1024))),

    }
