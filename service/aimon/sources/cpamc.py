"""CPAMC (CLIProxyAPI) proxy-group quota for the Proxy home view.

Reads accounts from `GET /v0/management/auth-files` and live usage per active
account through `POST /v0/management/api-call`, driven by the provider profiles
in `aimon/profiles/*.json` (see that README). Quota is pooled per proxy group:
sum(remaining) / (100 * accounts). The result is the compact `proxy` serial
line described in docs/PROTOCOL.md.

The management key (CPAMC_MANAGEMENT_KEY) and an optional address override
(CPAMC_URL, default http://127.0.0.1:8317) come from the environment or the
gitignored `service/.cpamc.env`. Keys, tokens, response bodies and account emails are
never logged.
"""
from __future__ import annotations

import json
import math
import os
import threading
import time
import urllib.error
import urllib.request
from datetime import datetime
from email.utils import parsedate_to_datetime
from pathlib import Path

from .. import log
from . import antigravity
from .claude_resets import parse_inventory

BASE = "http://127.0.0.1:8317"
PROFILE_DIR = Path(__file__).resolve().parents[1] / "profiles"
ENV_FILE = Path(__file__).resolve().parents[2] / ".cpamc.env"
ACCOUNTS_EVERY_S = 5.0  # local auth-files call only; live quota probes stay on LIVE_EVERY_S
LIVE_EVERY_S = 300.0
QUOTA_STALE_S = LIVE_EVERY_S + 60.0
# A rejected Claude account is rechecked at this slower pace until its reset, so an
# early reset (a banked reset spent, a provider-wide reset) is seen within minutes.
LIMITED_EVERY_S = 900.0
# Display order; the double-wide multi tile packs onto row 2.
ORDER = ["claude", "codex", "xai", "antigravity"]
NAMES = {"claude": "Claude", "codex": "Codex", "xai": "xAI", "antigravity": "Antigrav"}


def _setting(name: str) -> str:
    """Environment variable first, then the gitignored `service/.cpamc.env`."""
    val = os.environ.get(name, "")
    if not val and ENV_FILE.exists():
        for line in ENV_FILE.read_text(encoding="utf-8").splitlines():
            if line.startswith(name + "="):
                val = line.split("=", 1)[1].strip()
    return val


def load_key() -> str:
    return _setting("CPAMC_MANAGEMENT_KEY")


def load_base() -> str:
    """CPAMC address. Set CPAMC_URL (env or `.cpamc.env`) when it is not on this PC."""
    return (_setting("CPAMC_URL") or BASE).rstrip("/")


def _retry_after_seconds(headers: dict) -> float:
    """Read the upstream Retry-After forwarded by CPAMC."""
    value = next((value for name, value in headers.items() if name.lower() == "retry-after"), None)
    if isinstance(value, list):
        value = next(iter(value), None)
    if not isinstance(value, str):
        return 0
    value = value.strip()
    try:
        if value.isascii() and value.isdecimal():
            return float(int(value))
        deadline = parsedate_to_datetime(value)
        if deadline.tzinfo is not None:
            return max(0, deadline.timestamp() - time.time())
    except (ValueError, OverflowError, OSError):
        pass
    return 0


def load_profiles(directory: Path = PROFILE_DIR) -> dict:
    out = {}
    for p in sorted(directory.glob("*.json")):
        try:
            prof = json.loads(p.read_text(encoding="utf-8"))
            out[prof["provider"]] = prof
        except (OSError, ValueError, KeyError):
            log.warn("cpamc.bad_profile", file=p.name)
    return out


def _get(obj, path: str | None):
    if obj is None or not path:
        return None
    for part in path.split("."):
        if not isinstance(obj, dict):
            return None
        obj = obj.get(part)
    return obj


def _select(body, path: str, match: dict | None):
    """Resolve a dotted path where `name[*]` walks every list item."""
    nodes = [body]
    for part in path.split("."):
        nxt = []
        for n in nodes:
            if not isinstance(n, dict):
                continue
            if part.endswith("[*]"):
                v = n.get(part[:-3])
                if isinstance(v, list):
                    nxt.extend(v)
            elif part in n:
                nxt.append(n[part])
        nodes = nxt
    if match:
        nodes = [n for n in nodes if isinstance(n, dict) and all(n.get(k) == v for k, v in match.items())]
    return nodes[0] if nodes else None


def _epoch(v) -> float:
    if v is None or v == "":
        return 0.0
    if isinstance(v, (int, float)):
        return float(v)
    s = str(v)
    if s.isdigit():
        return float(s)
    try:
        return datetime.fromisoformat(s.replace("Z", "+00:00")).timestamp()
    except ValueError:
        return 0.0


def label_for(seconds: float) -> str:
    if seconds <= 0:
        return "?"
    if seconds < 86400:
        return f"{round(seconds / 3600)}h"
    return f"{round(seconds / 86400)}d"


def read_windows(profile: dict, body, missing: list | None = None) -> list[dict]:
    """Profile + one account's response -> [{pool, label, rem (0-100 or None), reset, len}].

    `missing` (optional) collects "pool/label" for profile windows absent from the body,
    so a renamed or dropped upstream bucket is logged instead of vanishing silently."""
    out = []
    for w in profile.get("windows", []):
        node = _select(body, w["path"], w.get("match"))
        if not isinstance(node, dict):
            if missing is not None and not w.get("optional"):
                missing.append(f"{w['pool']}/{w.get('label') or '?'}")
            continue
        if w.get("skip_if") and node.get(w["skip_if"]):
            continue  # e.g. a paused 5h bucket while the weekly is exhausted
        length = w.get("length_s")
        length = float(_get(node, length) or 0) if isinstance(length, str) else float(length or 0)
        if w.get("remaining"):
            raw = _get(node, w["remaining"])
            if raw is None and "missing" in w:
                raw = w["missing"]  # e.g. Antigravity drops remainingFraction once a bucket is spent
            rem = None if raw is None else float(raw) * (100 / w.get("scale", 1))
        elif w.get("used"):
            raw = _get(node, w["used"])
            rem = None if raw is None else 100 - float(raw) * (100 / w.get("scale", 100))
        else:
            rem = None
        text = ""
        if w.get("used_text"):
            used = _get(node, w["used_text"])
            limit = float(_get(node, w.get("limit")) or 0)
            if used is not None and limit > 0:
                rem = 100 - float(used) / limit * 100
            elif used is not None:
                text = w.get("text_fmt", "{}").format(used)  # no limit reported: raw figure
        if length <= 0 and not w.get("label"):
            continue  # empty window (e.g. a Free plan's unused secondary)
        out.append({"pool": w["pool"], "label": w.get("label") or label_for(length),
                    "rem": None if rem is None else max(0.0, min(100.0, rem)),
                    "reset": _epoch(_get(node, w.get("reset"))), "len": length, "text": text})
    return out


def header_windows(provider: str, signals: dict) -> list[dict]:
    """Fallback: rate-limit headers CPAMC observed on the account's last request."""
    out = []
    if provider == "claude":
        signals = {name.lower(): value for name, value in signals.items()}
        for lab, key, ln in (("5h", "5h", 18000), ("7d", "7d", 604800)):
            u = signals.get(f"anthropic-ratelimit-unified-{key}-utilization")
            if u is not None:
                out.append({"pool": "main", "label": lab, "rem": 100 - float(u) * 100,
                            "reset": _epoch(signals.get(f"anthropic-ratelimit-unified-{key}-reset")), "len": ln})
    elif provider == "codex":
        for side in ("Primary", "Secondary"):
            mins = float(signals.get(f"X-Codex-{side}-Window-Minutes") or 0)
            used = signals.get(f"X-Codex-{side}-Used-Percent")
            if mins > 0:
                out.append({"pool": "main", "label": label_for(mins * 60),
                            "rem": None if used is None else 100 - float(used),
                            "reset": _epoch(signals.get(f"X-Codex-{side}-Reset-At")), "len": mins * 60})
    return out


def needs_attention(acc: dict) -> bool:
    if acc.get("disabled"):
        return False
    msg = str(acc.get("status_message") or "").lower()
    if any(k in msg for k in ("rate_limit", "rate limit", "quota", "resource_exhausted", "429")):
        return False  # exhausted quota resolves by waiting; not actionable
    return (acc.get("status") not in ("active", None) or bool(acc.get("unavailable"))
            or bool(msg))


def _claude_quota_reset(headers: dict, now: float) -> float:
    """Return the latest future reset among explicitly rejected Claude windows."""
    signals = {name.lower(): value for name, value in headers.items()}
    prefix = "anthropic-ratelimit-unified-"
    if signals.get(prefix + "status") != "rejected":
        return 0.0
    reset_at = 0.0
    for window in ("5h", "7d"):
        if signals.get(f"{prefix}{window}-status") != "rejected":
            continue
        try:
            reset = _epoch(signals.get(f"{prefix}{window}-reset"))
        except (OverflowError, OSError):
            continue
        if math.isfinite(reset) and reset > now:
            reset_at = max(reset_at, reset)
    return reset_at


def _claude_limit_lifted(headers: dict, windows: list[dict]) -> bool:
    """True when a fresh usage probe shows quota left in every window CPAMC saw rejected."""
    signals = {name.lower(): value for name, value in headers.items()}
    rejected = [label for label in ("5h", "7d")
                if signals.get(f"anthropic-ratelimit-unified-{label}-status") == "rejected"]
    by_label = {w.get("label"): w for w in windows or []}
    return bool(rejected) and all(
        by_label.get(label, {}).get("rem") is not None and by_label[label]["rem"] >= 5
        for label in rejected)


def _confirmed_claude_windows(account: dict, now: float) -> list[dict]:
    """Use CPAMC's Anthropic observations while a confirmed limit still applies."""
    signals = {name.lower(): value for name, value in
               ((account.get("quota") or {}).get("signals") or {}).items()}
    if not _claude_quota_reset(signals, now):
        return []
    try:
        windows = header_windows("claude", signals)
    except (TypeError, ValueError, OverflowError, OSError):
        return []
    if len(windows) != 2:
        return []
    short, weekly = windows
    for window in windows:
        status = signals.get(f"anthropic-ratelimit-unified-{window['label']}-status")
        if status == "rejected" and math.isfinite(window["reset"]) and window["reset"] > now:
            window["rem"] = 0.0
        # A limited window can report utilization above 1.0; that is 0% left, not
        # an invalid reading that drops the account out of current quota.
        if not math.isfinite(window["rem"]) or window["rem"] > 100:
            return []
        window["rem"] = max(0.0, window["rem"])
    if not math.isfinite(weekly["reset"]) or weekly["reset"] <= now:
        return []
    if weekly["rem"] == 0:
        if not math.isfinite(short["reset"]) or short["reset"] <= now:
            short["reset"] = weekly["reset"]
    elif not math.isfinite(short["reset"]) or short["reset"] <= now:
        return []
    return windows


def _exhaust_short_windows(wins: list[dict]) -> list[dict]:
    """A pool whose 7d window has 0% left cannot use its 5h window either."""
    dead = {w["pool"] for w in wins if w["label"] in ("7d", "weekly") and w["rem"] is not None and w["rem"] <= 0}
    if not dead:
        return wins
    return [dict(w, rem=0.0) if w["pool"] in dead and w["label"] in ("5h", "session") else w for w in wins]


def _pct(rem: float) -> int:
    """Whole percent left. Any quota left shows at least 1%, so the display never reads a
    usable window (e.g. 0.41%) as a 0% cooldown; only a true 0 is exhausted."""
    return 1 if 0 < rem < 1 else round(rem)


def apply_cooldowns(wins: list[dict], cooldowns, pool_map: dict, now: float) -> list[dict]:
    """An active quota cooldown on a model means that pool is exhausted, whatever the quota
    endpoint says (Google reports 100% for Argon while CPAMC holds a 429 cooldown)."""
    hit = {}
    for c in cooldowns or []:
        if c.get("reason") != "quota":
            continue
        until = _epoch(c.get("retry_at"))
        if until <= now:
            continue
        for needle, pool in (pool_map or {}).items():
            if needle in str(c.get("model_key") or ""):
                hit[pool] = max(hit.get(pool, 0), until)
    if not hit:
        return wins
    return [dict(w, rem=0.0, reset=max(w.get("reset") or 0, hit[w["pool"]])) if w["pool"] in hit else w
            for w in wins]


def pool_groups(accounts: list[dict], live: dict, profiles: dict, now: float) -> list[dict]:
    """accounts: auth-files entries. live: auth_index -> windows (or None on failure)."""
    by_provider: dict[str, list] = {}
    for a in accounts:
        if not a.get("disabled") and not profiles.get(a.get("provider"), {}).get("hidden"):
            by_provider.setdefault(a.get("provider", "?"), []).append(a)
    order = [p for p in ORDER if p in by_provider] + sorted(p for p in by_provider if p not in ORDER)
    groups = []
    for prov in order:
        # auth_index is an opaque CPAMC identifier. Never send it to the display.
        accs = sorted(by_provider[prov], key=lambda a: str(a.get("auth_index") or a.get("id") or ""))
        prof = profiles.get(prov, {})
        tile = prof.get("tile", {})
        pools = tile.get("pools") or [{"id": "main", "label": NAMES.get(prov, prov.title())}]
        observed = []
        failed = attn = False
        per_acc = []
        fresh = []
        requires_probe = bool(prof.get("request"))
        for a in accs:
            entry = live.get(a.get("auth_index")) or {}
            checked_at = entry.get("checked_at")
            confirmed = (_confirmed_claude_windows(a, now)
                         if prov == "claude" and entry.get("quota_reset_at", 0) > now else [])
            if confirmed:
                wins = confirmed
            else:
                observed.append(checked_at)
                failed |= not entry.get("probe_ok")
                wins = entry.get("windows")
                if wins is None:
                    wins = header_windows(prov, (a.get("quota") or {}).get("signals") or {})
            fresh.append(bool(confirmed or (checked_at and int(now - checked_at) <= QUOTA_STALE_S
                                            and (entry.get("probe_ok") or not requires_probe))))
            attn |= bool(entry.get("auth_failed")) or (needs_attention(a) and not entry.get("probe_ok"))
            wins = apply_cooldowns(wins or [], a.get("cooldowns"), prof.get("cooldown_pools"), now)
            per_acc.append(_exhaust_short_windows(wins))
        # A confirmed quota limit is valid until its reset. Age the remaining
        # readings by their probe timestamps without restamping the cached data.
        age = int(max(0, now - min(observed, default=now))) if all(observed) else -1
        stale = age < 0 or age > QUOTA_STALE_S or (requires_probe and failed)
        current_count = sum(fresh)
        out_pools = []
        for pl in pools[:3]:
            labels = []
            for wins in per_acc:
                for w in wins:
                    if w["pool"] == pl["id"] and (w["label"], w["len"]) not in labels:
                        labels.append((w["label"], w["len"]))
            labels.sort(key=lambda x: x[1])
            ws = []
            for lab, _ in labels[:2]:
                cached, current_hits, detail = [], [], []
                for wins, current in zip(per_acc, fresh):
                    hit = next((w for w in wins if w["pool"] == pl["id"] and w["label"] == lab), None)
                    detail.append([_pct(hit["rem"]) if hit and hit["rem"] is not None else -1,
                                   int(hit["reset"]) if hit and hit["reset"] else 0])
                    if hit is not None:
                        (current_hits if current else cached).append(hit)
                # Retain the last displayable aggregate when this window has no current data.
                hits = current_hits or cached
                rems = [hit["rem"] for hit in hits if hit["rem"] is not None]
                # A reported deadline stays true until it passes, even when the
                # percentage beside it is cached. Never let a current account's
                # later reset hide a cached account's sooner one.
                resets = [hit["reset"] for hit in current_hits + cached if hit["reset"] > now]
                texts = [hit["text"] for hit in hits if hit.get("text")]
                r = _pct(sum(rems) / len(rems)) if rems else -1
                win = {"l": lab, "r": r, "z": int(min(resets)) if resets else 0}
                if not current_hits:
                    win["st"] = 1
                if len(accs) <= 8:
                    win["q"] = detail
                if r < 0 and len(texts) == 1:
                    win["v"] = texts[0][:8]  # raw figure for a provider without a limit
                ws.append(win)
            out_pools.append({"l": pl["label"], "w": ws})
        group = {"n": NAMES.get(prov, prov.title()), "c": len(accs), "a": int(bool(attn or stale)),
                 "age": age, "st": int(stale), "qc": current_count,
                 "ly": "m" if tile.get("layout") == "multi" else "r", "p": out_pools}
        if len(accs) <= 8:
            group["qf"] = sum(1 << i for i, current in enumerate(fresh) if current)
        # Banked manual resets per account, in sector order; -1 unknown.
        credits = [(live.get(a.get("auth_index")) or {}).get("rc", -1) for a in accs]
        if len(accs) <= 8 and (any(c >= 0 for c in credits) or prof.get("reset_inventory")):
            group["rc"] = credits
            expiry = [int((live.get(a.get("auth_index")) or {}).get("rx") or 0) for a in accs]
            if any(expiry):
                group["rx"] = expiry  # soonest banked-reset expiry per account, epoch s, 0 unknown
        groups.append(group)
    return groups[:6]


class CpamcSource:
    """Background poller. `line()` returns the latest `proxy` serial message."""

    def __init__(self, base: str | None = None, t3_home: Path | None = None, direct_enabled: bool = False):
        self.base = base or load_base()
        self.key = load_key()
        self.profiles = load_profiles()
        self.t3_home = t3_home or Path.home() / ".t3"
        # Direct T3-login probes call Google with agy's login; off unless the owner opts in.
        self.direct_enabled = direct_enabled
        self._direct_tokens: dict = {}  # synthetic auth_index -> T3 Token (or None when signed out)
        self._direct_access: dict = {}  # synthetic auth_index -> (access token, expiry epoch s)
        self._direct_sigs: dict = {}    # synthetic auth_index -> credential-free token signature
        self._accounts: list[dict] = []
        self._live: dict = {}
        self._next_live_at: dict[str, float] = {}
        self._missing: dict = {}  # (auth_index, url) -> last missing windows, so each change logs once
        self._ok_at = 0.0
        self._up = False
        self._lock = threading.Lock()
        self._stop = threading.Event()

    def _call(self, method: str, path: str, body: dict | None = None, timeout: float = 30):
        data = json.dumps(body).encode() if body is not None else None
        req = urllib.request.Request(self.base + path, data=data, method=method,
                                     headers={"Authorization": "Bearer " + self.key, "Content-Type": "application/json"})
        with urllib.request.urlopen(req, timeout=timeout) as r:
            return json.load(r)

    def _direct_accounts(self) -> list[dict]:
        """One account per profile marked `"direct": "t3"`, read with T3's own login.

        These providers never go through CPAMC (owner 2026-11-27: Google suspended
        a proxied Antigravity account). Their CPAMC auth files are ignored."""
        out = []
        for prov, prof in self.profiles.items():
            if prof.get("direct") != "t3":
                continue
            choice = antigravity.discover_token(self.t3_home)
            if choice.reason == antigravity.DISABLED_REASON:
                continue
            idx = "t3:" + (choice.profile or "signed-out")
            sig = antigravity.token_signature(choice.token)
            if sig is not None and sig != self._direct_sigs.get(idx) and not (self._live.get(idx) or {}).get("probe_ok"):
                self._next_live_at.pop(idx, None)
            self._direct_sigs[idx] = sig
            if choice.token is None:
                log.warn("cpamc.direct_no_login", provider=prov, reason=choice.reason)
            self._direct_tokens[idx] = choice.token
            out.append({"provider": prov, "auth_index": idx, "status": "active", "cooldowns": [],
                        "project_id": choice.token.project_id if choice.token else None})
        return out

    def _api_call(self, acc: dict, payload: dict) -> dict:
        """CPAMC `api-call` for proxied accounts; a direct HTTPS call for T3-login accounts."""
        idx = str(acc.get("auth_index") or "")
        if not idx.startswith("t3:"):
            return self._call("POST", "/v0/management/api-call", payload)
        token = self._direct_tokens.get(idx)
        if token is None:
            return {"status_code": 401}  # signed out: the owner must sign in to T3's Antigravity
        if token.access_token and not token.can_refresh:
            if token.access_expires is not None and time.time() >= token.access_expires - 30:
                return {"status_code": 0}
            access = token.access_token
        else:
            access, expires = self._direct_access.get(idx, (None, 0.0))
            if not access or time.time() > expires - 60:
                access, expires = antigravity.refresh_access_token(token, 10)
                self._direct_access[idx] = (access, expires)
        headers = {k: str(v).replace("$TOKEN$", access) for k, v in payload["header"].items()}
        data = payload.get("data")
        req = urllib.request.Request(payload["url"], data=data.encode() if data else None,
                                     method=payload["method"], headers=headers)
        try:
            with urllib.request.urlopen(req, timeout=15) as r:
                return {"status_code": r.status, "body": r.read(1_000_000).decode("utf-8", "replace")}
        except urllib.error.HTTPError as e:
            return {"status_code": e.code}

    def _credit_expiry(self, acc: dict, req: dict, url: str) -> int | None:
        """Soonest expiry (epoch s) of this account's available banked resets; None on failure.

        Read-only GET. Never call the sibling /consume endpoint: it spends a reset."""
        payload = {"auth_index": acc["auth_index"], "method": "GET", "url": url, "header": req["header"]}
        try:
            out = self._call("POST", "/v0/management/api-call", payload)
            if out.get("status_code") != 200:
                return None
            body = out.get("body")
            body = json.loads(body) if isinstance(body, str) else body
            times = [_epoch(c.get("expires_at")) for c in body.get("credits", [])
                     if isinstance(c, dict) and c.get("status") == "available"]
        except Exception as e:
            log.warn("cpamc.credit_expiry_error", err=type(e).__name__)
            return None
        times = [t for t in times if t > 0]
        return int(min(times)) if times else 0

    def _live_one(self, acc: dict, prof: dict) -> dict:
        req = prof["request"]
        data = req.get("data")
        if data:
            data = data.replace("{project_id}", acc.get("project_id") or "")
        for url in [req["url"], *req.get("fallback_urls", [])]:
            payload = {"auth_index": acc["auth_index"], "method": req["method"], "url": url, "header": req["header"]}
            if data:
                payload["data"] = data
            try:
                out = self._api_call(acc, payload)
            except Exception as e:
                log.warn("cpamc.live_error", provider=acc.get("provider"), err=type(e).__name__)
                continue
            status = out.get("status_code")
            if status == 429:
                retry_after = _retry_after_seconds(out.get("header") or {})
                log.warn("cpamc.rate_limited", provider=acc.get("provider"),
                         retry_s=round(max(LIVE_EVERY_S, retry_after)))
                return {"windows": None, "retry_after": retry_after}
            if status in (401, 403):
                log.warn("cpamc.probe_status", provider=acc.get("provider"), status=status)
                return {"windows": None, "auth_failed": True}
            if status != 200:
                log.warn("cpamc.probe_status", provider=acc.get("provider"), status=status)
                continue
            body = out.get("body")
            try:
                body = json.loads(body) if isinstance(body, str) else body
            except ValueError:
                continue
            missing: list[str] = []
            wins = read_windows(prof, body, missing)
            key = (acc.get("auth_index"), url)
            if missing and self._missing.get(key) != missing:
                log.warn("cpamc.window_missing", provider=acc.get("provider"), windows=",".join(missing))
            self._missing[key] = missing
            if wins and not missing and all(w["rem"] is not None or w.get("text") for w in wins):
                res = {"windows": wins, "probe_ok": True}
                if prof.get("reset_inventory"):
                    res.update(parse_inventory(_get(body, prof["reset_inventory"]), time.time()))
                credits = _get(body, prof.get("reset_credits"))
                if isinstance(credits, int):
                    res["rc"] = credits  # banked manual limit resets
                    if credits > 0 and prof.get("reset_credits_url"):
                        expiry = self._credit_expiry(acc, req, prof["reset_credits_url"])
                        if expiry is not None:
                            res["rx"] = expiry
                return res
            log.warn("cpamc.probe_incomplete", provider=acc.get("provider"))
        return {"windows": None}

    def poll_once(self) -> None:
        now = time.time()
        try:
            accounts = self._call("GET", "/v0/management/auth-files", timeout=10).get("files", [])
            up = True
        except Exception as e:
            log.warn("cpamc.unreachable", err=type(e).__name__)
            with self._lock:
                self._up = False
            return
        direct = {p for p, prof in self.profiles.items() if prof.get("direct") == "t3"}
        if direct:
            accounts = [a for a in accounts if a.get("provider") not in direct]
        if direct and self.direct_enabled:
            try:
                accounts += self._direct_accounts()
            except Exception as e:  # a broken T3 login read must not blank the other groups
                log.warn("cpamc.direct_error", err=type(e).__name__)
        indices = {a.get("auth_index") for a in accounts if a.get("auth_index") and not a.get("disabled")}
        live = {idx: value for idx, value in self._live.items() if idx in indices}
        self._next_live_at = {idx: value for idx, value in self._next_live_at.items() if idx in indices}
        self._direct_tokens = {idx: value for idx, value in self._direct_tokens.items() if idx in indices}
        self._direct_access = {idx: value for idx, value in self._direct_access.items() if idx in indices}
        self._direct_sigs = {idx: value for idx, value in self._direct_sigs.items() if idx in indices}
        for a in accounts:
            provider = a.get("provider")
            prof = self.profiles.get(provider)
            idx = a.get("auth_index")
            if a.get("disabled") or not prof or not idx:
                continue
            reset_at = 0.0
            signals = (a.get("quota") or {}).get("signals") or {}
            if provider == "claude":
                reset_at = _claude_quota_reset(signals, now)
                entry = live.get(idx, {})
                if reset_at and entry.get("early_reset_of") == reset_at:
                    reset_at = 0.0  # a probe already saw this limit lift before its reset
                if entry.get("quota_reset_at") and not reset_at:
                    # The limit ended: read the new quota now, not on the slow pace.
                    self._next_live_at[idx] = entry.get("rate_limit_retry_at") or 0
                if reset_at or "quota_reset_at" in entry:
                    live[idx] = {**entry, "quota_reset_at": reset_at}
            if now >= self._next_live_at.get(idx, 0):
                try:
                    res = dict(self._live_one(a, prof))
                except Exception as e:
                    log.warn("cpamc.probe_failed", provider=a.get("provider"), err=type(e).__name__)
                    res = {"windows": None}
                completed_at = time.time()
                every = LIVE_EVERY_S
                if reset_at:
                    every = LIMITED_EVERY_S
                    if res.get("probe_ok") and _claude_limit_lifted(signals, res.get("windows")):
                        # CPAMC's headers predate the reset; the fresh probe is the authority.
                        log.event("cpamc.limit_lifted_early", provider=provider)
                        res["early_reset_of"], res["quota_reset_at"] = reset_at, 0.0
                        every = LIVE_EVERY_S
                self._next_live_at[idx] = completed_at + max(every, res.get("retry_after", 0))
                for key in ("early_reset_of", "quota_reset_at"):
                    if key in live.get(idx, {}):
                        res.setdefault(key, live[idx][key])
                if res.get("probe_ok") and res.get("windows"):
                    res["checked_at"] = completed_at
                else:
                    # A failed probe retains the measurement, never its claim of freshness.
                    rate_limit_retry_at = self._next_live_at[idx] if "retry_after" in res else None
                    res = {**live.get(idx, {}), "probe_ok": False,
                           "auth_failed": bool(res.get("auth_failed")),
                           "rate_limit_retry_at": rate_limit_retry_at}
                if res.get("rc", 0) > 0 and "rx" not in res and "rx" in live.get(idx, {}):
                    res["rx"] = live[idx]["rx"]  # expiry lookup failed this round; keep the last one
                live[idx] = res
        with self._lock:
            self._accounts, self._live, self._up, self._ok_at = accounts, live, up, now
        log.event("cpamc.poll", accounts=len(accounts))

    def run(self) -> None:
        if not self.key:
            log.warn("cpamc.disabled", reason="no management key")
            return
        while not self._stop.is_set():
            try:
                self.poll_once()
            except Exception as e:  # never let the thread die
                log.warn("cpamc.poll_error", err=type(e).__name__)
            self._stop.wait(ACCOUNTS_EVERY_S)

    def stop(self) -> None:
        self._stop.set()

    def quota_rate_limits(self) -> dict:
        """Summarize upstream rate limits and quota resets by provider."""
        limits = {}
        with self._lock:
            for account in self._accounts:
                entry = self._live.get(account.get("auth_index"), {})
                retry_at = max(entry.get("rate_limit_retry_at") or 0, entry.get("quota_reset_at", 0))
                if not retry_at:
                    continue
                retry_at = math.ceil(retry_at)
                group = limits.setdefault(account["provider"], {"accounts": 0, "next_retry_at": retry_at})
                group["accounts"] += 1
                group["next_retry_at"] = min(group["next_retry_at"], retry_at)
        return limits

    def line(self) -> dict | None:
        if not self.key:
            return None
        now = time.time()
        with self._lock:
            if not self._ok_at and not self._accounts:
                return {"t": "proxy", "ts": int(now), "tz": time.localtime(now).tm_gmtoff or 0,
                        "up": 0, "age": 0, "qa": -1, "qs": 1, "attn": 1, "g": []}
            groups = pool_groups(self._accounts, self._live, self.profiles, now)
            up = self._up
            age = int(now - self._ok_at) if self._ok_at else 0
        attn = (not up) or any(g["a"] for g in groups)
        ages = [g["age"] for g in groups]
        quota_age = max(ages) if ages and all(age >= 0 for age in ages) else -1
        quota_stale = (not up) or any(g["st"] for g in groups)
        result = {"t": "proxy", "ts": int(now), "tz": time.localtime(now).tm_gmtoff or 0,
                  "up": int(up), "age": age, "qa": quota_age, "qs": int(quota_stale),
                  "attn": int(attn), "g": groups}
        # Preserve valid JSON and aggregate data if an unusually large fleet exceeds
        # the firmware's line buffer. Missing q means aggregate-only legacy mode.
        if len(json.dumps(result, separators=(",", ":")).encode()) > 4095:
            for group in reversed(groups):
                for pool in group["p"]:
                    for win in pool["w"]:
                        win.pop("q", None)
                if len(json.dumps(result, separators=(",", ":")).encode()) <= 4095:
                    break
        return result
