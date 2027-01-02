import os
import random
import time

import httpx
import jwt
from fastapi import HTTPException, Request
from jwt import PyJWKClient


PUBLIC_PATHS = {
    "/",
    "/health",
    "/ready",
    "/docs",
    "/openapi.json",
    "/redoc",
    "/v1/docs",
    "/v1/openapi.json",
    "/v1/redoc",
    "/integrations/google-drive/callback",
    "/api/integrations/google-drive/callback",
    "/v1/integrations/google-drive/callback",
    "/api/v1/integrations/google-drive/callback",
    "/telegram/webhook",
    "/v1/telegram/webhook",
    "/telegram/action",
    "/v1/telegram/action",
}

PUBLIC_PREFIXES = (
    "/brain/level-up",
    "/v1/brain/level-up",
    "/api/v1/brain/level-up",
)


def auth_required() -> bool:
    """Authentication is fail-closed; dev mode must explicitly opt in."""
    dev_mode = os.getenv("COGNIX_DEV_MODE", "false").strip().lower() in {"1", "true", "yes", "on"}
    if dev_mode:
        return False
    return os.getenv("COGNIX_AUTH_REQUIRED", "true").strip().lower() in {"1", "true", "yes", "on"}


def _http_get_with_retries(
    url: str,
    headers: dict[str, str],
    timeout: float = 10.0,
    attempts: int = 3,
) -> httpx.Response:
    """Bounded retry/backoff for external auth calls; never retries 401."""
    last_error: Exception | None = None
    for attempt in range(attempts):
        try:
            response = httpx.get(url, headers=headers, timeout=timeout)
            if response.status_code == 401:
                return response
            response.raise_for_status()
            return response
        except httpx.HTTPStatusError as exc:
            last_error = exc
            if exc.response.status_code == 401 or attempt == attempts - 1:
                raise
        except httpx.HTTPError as exc:
            last_error = exc
            if attempt == attempts - 1:
                raise
        if attempt < attempts - 1:
            time.sleep((2 ** attempt) + random.random())
    raise last_error or RuntimeError("Authentication request failed")


_JWKS_CLIENTS: dict[str, PyJWKClient] = {}


def _get_jwks_client(jwks_url: str) -> PyJWKClient:
    client = _JWKS_CLIENTS.get(jwks_url)
    if client is None:
        client = PyJWKClient(jwks_url)
        _JWKS_CLIENTS[jwks_url] = client
    return client


def _decode_token(token: str) -> dict:
    secret = os.getenv("COGNIX_JWT_SECRET", "").strip()
    jwks_url = os.getenv("COGNIX_JWT_JWKS_URL", "").strip()
    issuer = os.getenv("COGNIX_JWT_ISSUER", "").strip()
    audience = os.getenv("COGNIX_JWT_AUDIENCE", "").strip()
    options = {"verify_signature": True, "verify_exp": True, "verify_aud": bool(audience)}
    kwargs: dict[str, object] = {}
    if issuer:
        kwargs["issuer"] = issuer
    if audience:
        kwargs["audience"] = audience

    if not secret and not jwks_url:
        raise RuntimeError("JWT verification is not configured")

    try:
        unverified_header = jwt.get_unverified_header(token)
        alg = str(unverified_header.get("alg") or "").upper()
        # Route asymmetric tokens (e.g. Supabase ES256/RS256) to JWKS even when
        # COGNIX_JWT_SECRET is also configured, while pinning allowed algorithms.
        if jwks_url and alg in {"ES256", "RS256"}:
            key = _get_jwks_client(jwks_url).get_signing_key_from_jwt(token).key
            return jwt.decode(token, key, algorithms=["RS256", "ES256"], options=options, **kwargs)
        if secret and alg == "HS256":
            return jwt.decode(token, secret, algorithms=["HS256"], options=options, **kwargs)
        if jwks_url and not secret:
            key = _get_jwks_client(jwks_url).get_signing_key_from_jwt(token).key
            return jwt.decode(token, key, algorithms=["RS256", "ES256"], options=options, **kwargs)
        if secret and not jwks_url:
            return jwt.decode(token, secret, algorithms=["HS256"], options=options, **kwargs)
        raise jwt.InvalidAlgorithmError(f"Unsupported JWT algorithm: {alg or 'none'}")
    except jwt.PyJWTError as exc:
        raise HTTPException(status_code=401, detail={"code": "INVALID_TOKEN", "message": "Invalid or expired bearer token"}) from exc
    except Exception as exc:
        raise HTTPException(status_code=503, detail={"code": "AUTH_PROVIDER_UNAVAILABLE", "message": "Authentication provider is unavailable"}) from exc


def _verify_with_supabase(token: str) -> dict:
    base_url = os.getenv("COGNIX_SUPABASE_URL", "").strip().rstrip("/")
    publishable_key = os.getenv("COGNIX_SUPABASE_PUBLISHABLE_KEY", "").strip()
    if not base_url or not publishable_key:
        raise HTTPException(
            status_code=503,
            detail={"code": "AUTH_NOT_CONFIGURED", "message": "Authentication is enabled but JWT verification is not configured"},
        )

    try:
        response = _http_get_with_retries(
            f"{base_url}/auth/v1/user",
            headers={"apikey": publishable_key, "Authorization": f"Bearer {token}"},
            timeout=10.0,
            attempts=3,
        )
        if response.status_code == 401:
            raise HTTPException(status_code=401, detail={"code": "INVALID_TOKEN", "message": "Invalid or expired bearer token"})
        response.raise_for_status()
        user = response.json()
    except HTTPException:
        raise
    except Exception as exc:
        raise HTTPException(status_code=503, detail={"code": "AUTH_PROVIDER_UNAVAILABLE", "message": "Authentication provider is unavailable"}) from exc

    subject = user.get("id")
    if not isinstance(subject, str) or not subject:
        raise HTTPException(status_code=401, detail={"code": "INVALID_TOKEN", "message": "Token subject is required"})
    return {"sub": subject, "role": "authenticated", "email": user.get("email")}


def authenticate_request(request: Request) -> dict:
    path = request.url.path
    if not auth_required() or path in PUBLIC_PATHS or any(path.startswith(prefix) for prefix in PUBLIC_PREFIXES):
        return {"sub": "anonymous"}

    header = request.headers.get("authorization", "")
    if not header.lower().startswith("bearer "):
        raise HTTPException(status_code=401, detail={"code": "AUTH_REQUIRED", "message": "Bearer token required"})

    token = header[7:].strip()
    if not token:
        raise HTTPException(status_code=401, detail={"code": "INVALID_TOKEN", "message": "Bearer token required"})

    if os.getenv("COGNIX_JWT_SECRET", "").strip() or os.getenv("COGNIX_JWT_JWKS_URL", "").strip():
        return _decode_token(token)

    return _verify_with_supabase(token)


def get_current_owner_id(request: Request) -> str:
    """Return the authenticated owner established by the global auth middleware."""
    identity = getattr(request.state, "auth", None) or {}
    owner_id = identity.get("sub")
    if not isinstance(owner_id, str) or not owner_id or owner_id == "anonymous":
        raise HTTPException(status_code=401, detail={"code": "AUTH_REQUIRED", "message": "Authenticated owner required"})
    return owner_id
