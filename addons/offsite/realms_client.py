"""Pure-Python Microsoft/Xbox Device-Code OAuth and Minecraft Bedrock Realms world download client."""

from __future__ import annotations

import json
import time
import urllib.error
import urllib.parse
import urllib.request
from pathlib import Path
from typing import Any

# Public Xbox/Minecraft Bedrock OAuth client (standard device-code flow)
_LIVE_CLIENT_ID = "00000000441cc96b"
_LIVE_SCOPE = "service::user.auth.xboxlive.com::MBI_SSL"
_LIVE_DEVICE_URL = "https://login.live.com/oauth20_connect.srf"
_LIVE_TOKEN_URL = "https://login.live.com/oauth20_token.srf"
_XBL_USER_AUTH_URL = "https://user.auth.xboxlive.com/user/authenticate"
_XSTS_AUTH_URL = "https://xsts.auth.xboxlive.com/xsts/authorize"
_REALMS_RELYING_PARTY = "https://pocket.realms.minecraft.net/"
_REALMS_HOST = "https://pocket.realms.minecraft.net"


def _auth_cache_dir() -> Path:
    """Return a user-local config directory outside any project or Git repository."""
    try:
        import bpy

        user_cfg = bpy.utils.user_resource("CONFIG", path="offsite_auth", create=True)
        if user_cfg:
            p = Path(user_cfg)
            p.mkdir(parents=True, exist_ok=True)
            return p
    except Exception:
        pass
    p = Path.home() / ".offsite_auth"
    p.mkdir(parents=True, exist_ok=True)
    return p


def _token_file() -> Path:
    return _auth_cache_dir() / "realm_tokens.json"


def _load_cache() -> dict[str, Any]:
    fp = _token_file()
    if fp.is_file():
        try:
            return json.loads(fp.read_text(encoding="utf-8"))
        except Exception:
            return {}
    return {}


def _save_cache(data: dict[str, Any]) -> None:
    _token_file().write_text(json.dumps(data, indent=2), encoding="utf-8")


def _http_json(
    url: str,
    *,
    method: str = "GET",
    headers: dict[str, str] | None = None,
    form: dict[str, str] | None = None,
    json_body: dict[str, Any] | None = None,
    timeout: float = 20.0,
) -> dict[str, Any]:
    hdrs = dict(headers or {})
    body: bytes | None = None
    if form is not None:
        body = urllib.parse.urlencode(form).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/x-www-form-urlencoded")
    elif json_body is not None:
        body = json.dumps(json_body).encode("utf-8")
        hdrs.setdefault("Content-Type", "application/json")
        hdrs.setdefault("Accept", "application/json")

    req = urllib.request.Request(url, data=body, headers=hdrs, method=method)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            raw = resp.read().decode("utf-8")
            return json.loads(raw) if raw.strip() else {}
    except urllib.error.HTTPError as exc:
        err_body = exc.read().decode("utf-8", errors="ignore")
        try:
            parsed = json.loads(err_body)
            if isinstance(parsed, dict):
                parsed["_http_status"] = exc.code
                return parsed
        except Exception:
            pass
        raise RuntimeError(f"HTTP {exc.code} from {url}: {err_body[:240]}") from exc


def start_device_code_login() -> dict[str, Any]:
    """Step 1: Request a Microsoft Live device code so the user can sign in via browser."""
    resp = _http_json(
        _LIVE_DEVICE_URL,
        method="POST",
        form={
            "client_id": _LIVE_CLIENT_ID,
            "scope": _LIVE_SCOPE,
            "response_type": "device_code",
        },
    )
    if "device_code" not in resp or "user_code" not in resp:
        raise RuntimeError(f"Unexpected Microsoft device-code response: {resp}")
    cache = _load_cache()
    cache["pending_device"] = {
        "device_code": resp["device_code"],
        "user_code": resp["user_code"],
        "verification_uri": resp.get("verification_uri", "https://www.microsoft.com/link"),
        "expires_at": time.time() + float(resp.get("expires_in", 900)),
    }
    _save_cache(cache)
    return cache["pending_device"]


def complete_device_code_login() -> dict[str, Any]:
    """Step 2: Exchange the authorized device code for Live -> Xbox -> Realms XSTS tokens."""
    cache = _load_cache()
    pending = cache.get("pending_device")
    if not pending:
        raise RuntimeError("No pending sign-in found. Click 'Start Realm Sign-In' first.")
    if time.time() > float(pending.get("expires_at", 0)):
        raise RuntimeError("Device code expired. Click 'Start Realm Sign-In' again.")

    tok = _http_json(
        f"{_LIVE_TOKEN_URL}?client_id={_LIVE_CLIENT_ID}",
        method="POST",
        form={
            "client_id": _LIVE_CLIENT_ID,
            "device_code": pending["device_code"],
            "grant_type": "urn:ietf:params:oauth:grant-type:device_code",
        },
    )
    if "error" in tok:
        err = tok["error"]
        if err == "authorization_pending":
            raise RuntimeError(
                f"Sign-in still pending. Open {pending['verification_uri']} and enter code {pending['user_code']} first."
            )
        raise RuntimeError(f"Microsoft sign-in failed ({err}): {tok.get('error_description', '')}")

    cache["live"] = {
        "access_token": tok["access_token"],
        "refresh_token": tok.get("refresh_token", ""),
        "expires_at": time.time() + float(tok.get("expires_in", 3600)) - 60,
    }
    cache.pop("pending_device", None)
    _save_cache(cache)
    return ensure_realms_xsts_token(force_refresh=True)


def _refresh_live_token(cache: dict[str, Any]) -> str:
    live = cache.get("live", {})
    if live.get("access_token") and time.time() < float(live.get("expires_at", 0)):
        return str(live["access_token"])
    rt = live.get("refresh_token")
    if not rt:
        raise RuntimeError("Not signed in to Minecraft Realms. Click 'Start Realm Sign-In'.")
    tok = _http_json(
        _LIVE_TOKEN_URL,
        method="POST",
        form={
            "client_id": _LIVE_CLIENT_ID,
            "scope": _LIVE_SCOPE,
            "grant_type": "refresh_token",
            "refresh_token": rt,
        },
    )
    if "access_token" not in tok:
        raise RuntimeError(f"Failed to refresh Microsoft token: {tok}")
    cache["live"] = {
        "access_token": tok["access_token"],
        "refresh_token": tok.get("refresh_token", rt),
        "expires_at": time.time() + float(tok.get("expires_in", 3600)) - 60,
    }
    _save_cache(cache)
    return str(tok["access_token"])


def ensure_realms_xsts_token(force_refresh: bool = False) -> dict[str, Any]:
    """Return a valid cached (or freshly exchanged) XBL3.0 XSTS token for pocket.realms.minecraft.net."""
    cache = _load_cache()
    xsts = cache.get("realms_xsts", {})
    if not force_refresh and xsts.get("token") and xsts.get("uhs") and time.time() < float(xsts.get("expires_at", 0)):
        return xsts

    access_token = _refresh_live_token(cache)

    # Exchange Live access token -> Xbox Live User Token
    xbl_resp = _http_json(
        _XBL_USER_AUTH_URL,
        method="POST",
        headers={"x-xbl-contract-version": "1"},
        json_body={
            "RelyingParty": "http://auth.xboxlive.com",
            "TokenType": "JWT",
            "Properties": {
                "AuthMethod": "RPS",
                "SiteName": "user.auth.xboxlive.com",
                "RpsTicket": f"t={access_token}",
            },
        },
    )
    if "Token" not in xbl_resp:
        raise RuntimeError(f"Xbox Live authentication failed: {xbl_resp}")

    # Exchange Xbox User Token -> Realms XSTS Token
    xsts_resp = _http_json(
        _XSTS_AUTH_URL,
        method="POST",
        headers={"x-xbl-contract-version": "1"},
        json_body={
            "RelyingParty": _REALMS_RELYING_PARTY,
            "TokenType": "JWT",
            "Properties": {
                "UserTokens": [xbl_resp["Token"]],
                "SandboxId": "RETAIL",
            },
        },
    )
    if "Token" not in xsts_resp:
        raise RuntimeError(
            f"Xbox XSTS Realms authorization failed: {xsts_resp}. "
            "As a fallback, download your Realm world inside Minecraft (Edit World -> Download World) and import it via World Folder."
        )

    uhs = xsts_resp["DisplayClaims"]["xui"][0]["uhs"]
    xsts_info = {
        "uhs": uhs,
        "token": xsts_resp["Token"],
        "expires_at": time.time() + 3600.0,
    }
    cache["realms_xsts"] = xsts_info
    _save_cache(cache)
    return xsts_info


def is_signed_in() -> bool:
    cache = _load_cache()
    return bool(cache.get("live", {}).get("refresh_token"))


def _realms_headers(client_version: str = "1.21.50") -> dict[str, str]:
    xsts = ensure_realms_xsts_token()
    return {
        "Authorization": f"XBL3.0 x={xsts['uhs']};{xsts['token']}",
        "User-Agent": "MCPE/UWP",
        "Client-Version": client_version,
        "Accept": "application/json",
    }


def list_bedrock_realms() -> list[dict[str, Any]]:
    """List Bedrock Realms accessible to the signed-in Xbox Live account."""
    resp = _http_json(f"{_REALMS_HOST}/worlds", method="GET", headers=_realms_headers())
    servers = resp.get("servers", [])
    realms: list[dict[str, Any]] = []
    for srv in servers:
        realms.append(
            {
                "id": int(srv["id"]),
                "name": str(srv.get("name", f"Realm #{srv['id']}")),
                "active_slot": int(srv.get("activeSlot", 1)),
                "owner": str(srv.get("owner", "")),
                "state": str(srv.get("state", "")),
            }
        )
    return realms


def download_realm_mcworld(realm_id: int, slot_id: int = 1, out_path: str | Path | None = None) -> Path:
    """Download the latest active snapshot of a Bedrock Realm as a local .mcworld file."""
    info = _http_json(
        f"{_REALMS_HOST}/archive/download/world/{int(realm_id)}/{int(slot_id)}/latest",
        method="GET",
        headers=_realms_headers(),
        timeout=30.0,
    )
    dl_url = info.get("downloadUrl") or info.get("downloadLink")
    if not dl_url:
        raise RuntimeError(f"Realms API did not return a download link: {info}")

    dl_headers: dict[str, str] = {"User-Agent": "MCPE/UWP"}
    if info.get("token"):
        dl_headers["Authorization"] = f"Bearer {info['token']}"

    dst = Path(out_path) if out_path else (_auth_cache_dir() / f"realm_{realm_id}_slot_{slot_id}.mcworld")
    dst.parent.mkdir(parents=True, exist_ok=True)

    req = urllib.request.Request(dl_url, headers=dl_headers, method="GET")
    with urllib.request.urlopen(req, timeout=180.0) as resp, open(dst, "wb") as out_f:
        while True:
            chunk = resp.read(262144)
            if not chunk:
                break
            out_f.write(chunk)
    return dst
