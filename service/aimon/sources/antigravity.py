"""Read-only Antigravity (Gemini) quota probe using the stored T3 login.

T3's provider status cache for the `antigravity` driver no longer carries
usable Gemini quota windows. Gemini quota is available from the same read-only
`v1internal:fetchAvailableModels` and `v1internal:retrieveUserQuotaSummary`
POSTs using the enabled T3 Antigravity instance's stored login.
`quotaInfo.remainingFraction` is a fraction REMAINING (not used),
`weeklyQuotaInfo` is optional.

This module never writes T3/agy state, prints credentials, raw responses or
request exception text. Legacy `acp_token.json` tokens are refreshed in memory;
`agy`-managed `antigravity-oauth-token` access tokens are read directly without
refreshing. Polling is every five minutes on success and failure. On a failed
refresh the last good accounts are returned unchanged, keeping their original
`checked_at` so the display ages them honestly.
"""

from __future__ import annotations

import hashlib
import json
import math
import re
import time
import urllib.error
import urllib.parse
import urllib.request
from dataclasses import dataclass
from pathlib import Path

from .. import log
from ..models import Account, Window

TOKEN_ENDPOINT = "https://oauth2.googleapis.com/token"
QUOTA_ENDPOINTS = ("https://daily-cloudcode-pa.googleapis.com", "https://cloudcode-pa.googleapis.com")
USER_AGENT = "antigravity/hub/2.34.0 windows/amd64"
MAX_BODY = 512 * 1024

OAUTH_TOKEN_FILE = "antigravity-oauth-token"
LEGACY_TOKEN_FILE = "acp_token.json"
DISABLED_REASON = "disabled in T3"
EXPIRED_REASON = "token expired"

ANTIGRAV_NAME = "Antigrav"
ARGON_MODEL = "gemini-4-argon"
ANTIGRAV_COLOR = "4285f4"
ANTIGRAV_UNAVAILABLE = "quota unavailable"


class QuotaError(Exception):
    """Bounded, credential-free failure with a short display-safe reason."""

    def __init__(self, reason: str):
        super().__init__(reason)
        self.reason = reason


@dataclass
class Token:
    client_id: str | None = None
    client_secret: str | None = None
    refresh_token: str | None = None
    project_id: str | None = None
    access_token: str | None = None
    access_expires: float | None = None

    @property
    def can_refresh(self) -> bool:
        return bool(self.client_id and self.client_secret and self.refresh_token)


@dataclass
class TokenChoice:
    token: Token | None
    profile: str | None
    reason: str | None  # why no token, when token is None


def _iso(value) -> float | None:
    if not value:
        return None
    from datetime import datetime

    text = re.sub(r"\.(\d{6})\d+", r".\1", str(value).replace("Z", "+00:00"))
    try:
        return datetime.fromisoformat(text).timestamp()
    except ValueError:
        return None


def profile_dir_key(instance_id: str) -> str:
    """T3 hashes Antigravity instance IDs to derive the profile folder name."""
    return hashlib.sha256(instance_id.encode("utf-8")).hexdigest()


def _oauth_token_file(t3_home: Path, profile: str) -> Path:
    return t3_home / "userdata" / "providers" / "antigravity" / profile / "antigravity-acp" / OAUTH_TOKEN_FILE


def _token_file(t3_home: Path, profile: str) -> Path:
    return t3_home / "userdata" / "providers" / "antigravity" / profile / "antigravity-acp" / LEGACY_TOKEN_FILE


def _has_token_file(t3_home: Path, profile: str) -> bool:
    return _oauth_token_file(t3_home, profile).is_file() or _token_file(t3_home, profile).is_file()


def _instances(t3_home: Path) -> dict:
    try:
        settings = json.loads((t3_home / "userdata" / "settings.json").read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return {}
    instances = settings.get("providerInstances")
    return instances if isinstance(instances, dict) else {}


def _cache_fingerprints(t3_home: Path) -> list[tuple[str, str]]:
    """(instance id, credential fingerprint) for enabled antigravity caches."""
    found = []
    for path in sorted((t3_home / "caches").glob("*.json")):
        try:
            doc = json.loads(path.read_text(encoding="utf-8"))
        except (OSError, ValueError):
            continue
        if not isinstance(doc, dict) or doc.get("driver") != "antigravity" or not doc.get("enabled", True):
            continue
        fp = (doc.get("usageLimits") or {}).get("credentialFingerprint")
        if isinstance(fp, str) and fp:
            found.append((str(doc.get("instanceId") or path.stem), fp))
    return found


def _read_token(path: Path) -> Token | None:
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict):
        return None
    required = (doc.get("client_id"), doc.get("client_secret"), doc.get("refresh_token"))
    if not all(isinstance(v, str) and v for v in required):
        return None
    project = doc.get("project_id")
    return Token(required[0], required[1], required[2], project if isinstance(project, str) and project else None)


def _read_oauth_token(path: Path) -> Token | None:
    """Read an agy-managed `antigravity-oauth-token` without touching refresh_token or email."""
    try:
        doc = json.loads(path.read_text(encoding="utf-8"))
    except (OSError, ValueError):
        return None
    if not isinstance(doc, dict):
        return None
    tok = doc.get("token")
    if not isinstance(tok, dict):
        return None
    access = tok.get("access_token")
    if not isinstance(access, str) or not access:
        return None
    return Token(access_token=access, access_expires=_iso(tok.get("expiry")))


def _read_profile_token(t3_home: Path, profile: str) -> Token | None:
    oauth = _oauth_token_file(t3_home, profile)
    if oauth.is_file():
        return _read_oauth_token(oauth)
    legacy = _token_file(t3_home, profile)
    if legacy.is_file():
        return _read_token(legacy)
    return None


def token_signature(token: Token | None) -> tuple | None:
    """Credential-free digest used only to detect on-disk token rotation/refresh."""
    if token is None:
        return None
    if token.access_token:
        digest = hashlib.sha256(token.access_token.encode("utf-8")).hexdigest()[:12]
        return ("oauth", token.access_expires, digest)
    if token.refresh_token:
        digest = hashlib.sha256(token.refresh_token.encode("utf-8")).hexdigest()[:12]
        return ("legacy", token.project_id, digest)
    return None


def _unique(items: list[str]) -> list[str]:
    seen, out = set(), []
    for item in items:
        if item not in seen:
            seen.add(item)
            out.append(item)
    return out


def discover_token(t3_home: Path) -> TokenChoice:
    """Pick the enabled T3 Antigravity token without cross-account mixing.

    When `settings.json` defines Antigravity provider instances, only enabled
    instances are eligible (matched by `sha256(instance_id)`, raw instance id,
    or enabled cache fingerprint) and disabled profiles are never used as a
    fallback. Minimal setups without `settings.json` entries keep the legacy
    fingerprint/default/sole-profile lookup.
    """
    base = t3_home / "userdata" / "providers" / "antigravity"
    try:
        profiles = [p.name for p in base.iterdir() if p.is_dir() and _has_token_file(t3_home, p.name)]
    except OSError:
        profiles = []

    instances = _instances(t3_home)
    ag_instances = {
        iid: inst for iid, inst in instances.items()
        if isinstance(inst, dict) and inst.get("driver") == "antigravity"
    }
    cache_fp = dict(_cache_fingerprints(t3_home))

    if ag_instances:
        enabled = [iid for iid, inst in ag_instances.items() if inst.get("enabled", True)]
        if not enabled:
            return TokenChoice(None, None, DISABLED_REASON)
        candidates: list[str] = []
        for iid in enabled:
            for candidate in (profile_dir_key(iid), iid, cache_fp.get(iid)):
                if candidate and candidate in profiles:
                    if candidate not in candidates:
                        candidates.append(candidate)
                    break
        if not candidates:
            return TokenChoice(None, None, "no stored login")
        if len(candidates) > 1:
            return TokenChoice(None, None, "ambiguous account")
        profile = candidates[0]
    else:
        if not profiles:
            return TokenChoice(None, None, "no stored login")
        candidates = []
        for fp in cache_fp.values():
            if fp in profiles and fp not in candidates:
                candidates.append(fp)
        if not candidates and "antigravity" in profiles:
            candidates.append("antigravity")
        if not candidates and len(profiles) == 1:
            candidates.append(profiles[0])
        if len(candidates) != 1:
            return TokenChoice(None, None, "ambiguous account")
        profile = candidates[0]

    token = _read_profile_token(t3_home, profile)
    if token is None:
        return TokenChoice(None, None, "unreadable login")
    return TokenChoice(token, profile, None)


def _post_json(url: str, data: bytes, headers: dict, timeout: float) -> dict:
    req = urllib.request.Request(url, data=data, method="POST", headers=headers)
    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            status = getattr(resp, "status", 200)
            raw = resp.read(MAX_BODY + 1)
    except (urllib.error.URLError, OSError, ValueError) as e:
        raise QuotaError(f"request failed ({type(e).__name__})") from None
    if status != 200:
        raise QuotaError(f"http {status}")
    if len(raw) > MAX_BODY:
        raise QuotaError("response too large")
    try:
        doc = json.loads(raw.decode("utf-8"))
    except (UnicodeDecodeError, ValueError):
        raise QuotaError("malformed response") from None
    if not isinstance(doc, dict):
        raise QuotaError("malformed response")
    return doc


def refresh_access_token(token: Token, timeout: float) -> tuple[str, float]:
    body = urllib.parse.urlencode(
        {
            "client_id": token.client_id,
            "client_secret": token.client_secret,
            "refresh_token": token.refresh_token,
            "grant_type": "refresh_token",
        }
    ).encode()
    doc = _post_json(TOKEN_ENDPOINT, body, {"Content-Type": "application/x-www-form-urlencoded"}, timeout)
    access = doc.get("access_token")
    expires = doc.get("expires_in")
    if not isinstance(access, str) or not access or not isinstance(expires, (int, float)) or isinstance(expires, bool):
        raise QuotaError("malformed token response")
    return access, time.time() + float(expires)


def fetch_models(token: Token, access_token: str, timeout: float) -> dict:
    """POST fetchAvailableModels, returning the decoded model map only."""
    body = json.dumps({"project": token.project_id} if token.project_id else {}).encode()
    last: QuotaError | None = None
    for base in QUOTA_ENDPOINTS:
        try:
            doc = _post_json(
                f"{base}/v1internal:fetchAvailableModels",
                body,
                {
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                    "User-Agent": USER_AGENT,
                },
                timeout,
            )
        except QuotaError as e:
            last = e
            continue
        models = doc.get("models")
        if isinstance(models, dict) and models:
            return models
        last = QuotaError("no models reported")
    raise last or QuotaError("no models reported")


def fetch_quota_summary(token: Token, access_token: str, timeout: float) -> list[dict]:
    """POST retrieveUserQuotaSummary, returning the flat bucket list only.

    This is the source behind agy's /usage: it carries the Gemini weekly and the
    separate Argon weekly that fetchAvailableModels omits.
    """
    body = json.dumps({"project": token.project_id} if token.project_id else {}).encode()
    last: QuotaError | None = None
    for base in QUOTA_ENDPOINTS:
        try:
            doc = _post_json(
                f"{base}/v1internal:retrieveUserQuotaSummary",
                body,
                {
                    "Authorization": f"Bearer {access_token}",
                    "Content-Type": "application/json",
                    "User-Agent": USER_AGENT,
                },
                timeout,
            )
        except QuotaError as e:
            last = e
            continue
        buckets = [
            b
            for g in doc.get("groups") or []
            if isinstance(g, dict)
            for b in g.get("buckets") or []
            if isinstance(b, dict) and isinstance(b.get("bucketId"), str)
        ]
        if buckets:
            return buckets
        last = QuotaError("no buckets reported")
    raise last or QuotaError("no buckets reported")


def _bucket_window(buckets: list[dict], bucket_id: str, window_id: str, kind: str, label: str, mins: int) -> Window | None:
    for b in buckets:
        if b.get("bucketId") != bucket_id or b.get("disabled"):
            continue
        fraction = b.get("remainingFraction", 0)  # an absent fraction means exhausted
        used = fraction_to_used(fraction)
        if used is None:
            return None
        return Window(window_id, kind, label, used, _iso(b.get("resetTime")), mins)
    return None


def apply_summary(accounts: list[Account], buckets: list[dict], now: float) -> list[Account]:
    """Overlay summary buckets (Gemini 5h/7d) on the model-derived Antigrav account."""
    if not accounts:
        return accounts
    antigrav = accounts[0]
    five = _bucket_window(buckets, "gemini-5h", "antigravity-5h", "session", "5h", 300)
    week = _bucket_window(buckets, "gemini-weekly", "antigravity-7d", "weekly", "7d", 10080)
    keep = [w for w in antigrav.windows if not (
        (five and w.kind == "session") or (week and w.kind == "weekly"))]
    antigrav.windows = sorted(keep + [w for w in (five, week) if w], key=lambda w: w.kind != "session")
    if antigrav.windows:
        antigrav.checked_at, antigrav.unavailable = now, None
    return accounts


def _family(model_id: str, model: dict) -> str | None:
    provider = model.get("modelProvider")
    if provider == "MODEL_PROVIDER_GOOGLE" or model_id.startswith("gemini-"):
        return "gemini"
    if provider == "MODEL_PROVIDER_ANTHROPIC" or model_id.startswith("claude-"):
        return "claude"
    if provider == "MODEL_PROVIDER_OPENAI" or model_id.startswith("gpt-"):
        return "gpt"
    return None


def fraction_to_used(fraction) -> float | None:
    """quotaInfo.remainingFraction is remaining; the display works in USED percent."""
    if isinstance(fraction, bool) or not isinstance(fraction, (int, float)):
        return None
    if not math.isfinite(fraction):
        return None
    return (1.0 - min(max(float(fraction), 0.0), 1.0)) * 100.0


def _quota_window(window_id: str, kind: str, label: str, quota, mins: int | None) -> Window | None:
    if not isinstance(quota, dict):
        return None
    used = fraction_to_used(quota.get("remainingFraction"))
    if used is None:
        return None
    return Window(
        id=window_id,
        kind=kind,
        label=label,
        used_percent=used,
        resets_at=_iso(quota.get("resetTime")),
        window_mins=mins,
    )


def _clean_models(models) -> dict:
    if not isinstance(models, dict):
        raise QuotaError("malformed models")
    return {mid: m for mid, m in models.items() if isinstance(mid, str) and isinstance(m, dict)}


def _gemini_windows(models: dict) -> list[Window]:
    """Worst reported Gemini model quota per window; never family/3p substitution."""
    session: list[Window] = []
    weekly: list[Window] = []
    for mid, model in models.items():
        if mid == ARGON_MODEL or _family(mid, model) != "gemini":
            continue
        w = _quota_window(f"{mid}-quota", "session", "5h", model.get("quotaInfo"), 300)
        if w:
            session.append(w)
        w = _quota_window(f"{mid}-weekly", "weekly", "7d", model.get("weeklyQuotaInfo"), 10080)
        if w:
            weekly.append(w)
    windows: list[Window] = []
    if session:
        worst = max(session, key=lambda w: w.used_percent or 0.0)
        earliest_reset = min((w.resets_at for w in session if w.resets_at is not None), default=worst.resets_at)
        windows.append(Window("antigravity-5h", "session", "5h", worst.used_percent, earliest_reset, 300))
    if weekly:
        worst = max(weekly, key=lambda w: w.used_percent or 0.0)
        earliest_reset = min((w.resets_at for w in weekly if w.resets_at is not None), default=worst.resets_at)
        windows.append(Window("antigravity-7d", "weekly", "7d", worst.used_percent, earliest_reset, 10080))
    return windows


def accounts_from_models(models, now: float) -> list[Account]:
    """Build the stable Antigrav account from one model map."""
    clean = _clean_models(models)
    antigrav = Account(
        instance_id="antigravity_direct",
        name=ANTIGRAV_NAME,
        driver="antigravity",
        plan=None,
        color=ANTIGRAV_COLOR,
        source="antigravity_direct",
    )
    antigrav.windows = _gemini_windows(clean)
    if antigrav.windows:
        antigrav.checked_at = now
    else:
        antigrav.unavailable = "no Gemini quota"
    return [antigrav]


def placeholder_accounts(reason: str) -> list[Account]:
    """Stable cell even before the first successful probe."""
    return [
        Account("antigravity_direct", ANTIGRAV_NAME, "antigravity", None, ANTIGRAV_COLOR,
                unavailable=reason, source="antigravity_direct"),
    ]


def _copy(accounts: list[Account]) -> list[Account]:
    return [
        Account(
            instance_id=a.instance_id,
            name=a.name,
            driver=a.driver,
            plan=a.plan,
            color=a.color,
            windows=[Window(w.id, w.kind, w.label, w.used_percent, w.resets_at, w.window_mins) for w in a.windows],
            checked_at=a.checked_at,
            source=a.source,
            unavailable=a.unavailable,
            reset_credits=a.reset_credits,
        )
        for a in accounts
    ]


class AntigravityReader:
    """Five-minute, guarded direct Gemini quota source with last-good retention."""

    def __init__(self, t3_home: Path, refresh_s: float = 300.0, timeout_s: float = 8.0):
        self.t3_home = t3_home
        self.refresh_s = max(300.0, refresh_s)
        self.timeout_s = min(30.0, max(1.0, timeout_s))
        self._next = 0.0
        self._good: list[Account] | None = None
        self._access: str | None = None
        self._access_expires = 0.0
        self._profile: str | None = None
        self._token_sig: tuple | None = None
        self._reason: str | None = None

    def read(self, now: float) -> list[Account]:
        choice = discover_token(self.t3_home)
        if choice.reason == DISABLED_REASON:
            self._profile = None
            self._good = None
            self._access = None
            self._access_expires = 0.0
            self._token_sig = None
            self._reason = None
            self._next = 0.0
            return []
        sig = token_signature(choice.token)
        if choice.profile is not None and choice.profile != self._profile:
            self._access = None
            self._access_expires = 0.0
            self._good = None
            self._reason = None
            self._profile = choice.profile
            self._token_sig = sig
            self._next = 0.0
        elif sig is not None and sig != self._token_sig and (self._good is None or self._reason is not None):
            self._token_sig = sig
            self._next = 0.0
        if now < self._next:
            return self._current()
        self._next = now + self.refresh_s
        try:
            accounts = self._fetch(now, choice)
        except QuotaError as e:
            self._reason = e.reason
            log.warn("antigravity.failed", reason=e.reason)
            return self._current()
        except Exception as e:  # a broken probe must never blank the account cells
            self._reason = "probe failed"
            log.warn("antigravity.failed", err=type(e).__name__)
            return self._current()
        self._good = accounts
        self._token_sig = sig
        self._reason = None
        log.event("antigravity.probe", accounts=len(accounts), windows=sum(len(a.windows) for a in accounts))
        return _copy(accounts)

    def _current(self) -> list[Account]:
        if self._good is not None:
            return _copy(self._good)  # original checked_at stays untouched
        return placeholder_accounts(self._reason or ANTIGRAV_UNAVAILABLE)

    def _access_token(self, token: Token, now: float) -> str:
        if token.access_token and not token.can_refresh:
            if token.access_expires is not None and now >= token.access_expires - 30:
                raise QuotaError(EXPIRED_REASON)
            return token.access_token
        if self._access and now < self._access_expires - 60:
            return self._access
        access, expires = refresh_access_token(token, self.timeout_s)
        self._access, self._access_expires = access, expires
        return access

    def _fetch(self, now: float, choice: TokenChoice | None = None) -> list[Account]:
        if choice is None:
            choice = discover_token(self.t3_home)
        if choice.token is None:
            raise QuotaError(choice.reason or "no stored login")
        if choice.profile != self._profile:  # never reuse another profile's token
            self._access, self._access_expires, self._profile = None, 0.0, choice.profile
            self._good = None
        self._token_sig = token_signature(choice.token)
        access = self._access_token(choice.token, now)
        models = fetch_models(choice.token, access, self.timeout_s)
        accounts = accounts_from_models(models, now)
        try:
            buckets = fetch_quota_summary(choice.token, access, self.timeout_s)
        except QuotaError as e:  # models-only data is still honest, just without weekly
            log.warn("antigravity.summary_failed", reason=e.reason)
            return accounts
        return apply_summary(accounts, buckets, now)
