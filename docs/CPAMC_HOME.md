# CPAMC Home view — idea (2026-10-30)

Current callback/Neon findings: [CPAMC login notes](CPAMC_LOGIN.md). Claude reset
credits and short 5h ETA highlighting are documented in [protocol](PROTOCOL.md).

Status: implemented and installed; published as part of v1.15.0. Historical research and decisions follow. Current behavior is described in [UI](UI.md), [protocol](PROTOCOL.md) and [release evidence](RELEASE_1.15.0.md).

## Goal
A glance at what's left in the tank, per CPAMC proxy group. It replaces the
Console as the default Home. The Console stays selectable and configurable.

## Decisions
- **Unit of display:** one tile per CPAMC proxy group (e.g. "Claude — 16%"),
  laid out like today's Console tiles.
- **Quota windows:** match the current page (session/5h plus weekly) if CPAMC
  exposes them; research decides.
- **Group total:** pooled remaining. 2 accounts at 20% and 30% →
  (20+30)/200 = 25%.
- **Reset countdown:** only the next reset coming up in the group.
- **Danger icon:** only for things the owner must act on (expired or invalid
  auth, disabled account, proxy unreachable, config errors). Exhausted quota
  doesn't count, because waiting resolves it.
- **Data source:** CPAMC management API at `http://127.0.0.1:8317/` by default (override with `CPAMC_URL` in the gitignored `service/.cpamc.env`, e.g. for a CPAMC on another machine), using an
  API key kept out of the repo (env var / gitignored dotfile).

## Open questions for research
- Which endpoints expose per-account quota, windows and reset times?
- How are proxy groups defined and enumerated?
- Which account/auth states count as "needs attention"?
- Polling cost and rate limits; what to show when CPAMC is stale.

## Research findings (2026-10-30, live CPAMC)
Source: `GET /v0/management/auth-files` with `Authorization: Bearer <management key>`.
One call returns every account, so it's the only endpoint Home needs.

Per account: `provider` (the proxy group: claude, codex, antigravity, xai, devin),
`status`, `status_message`, `disabled`, `unavailable`, `cooldowns[]`,
`quota.observed_at`, `quota.signals`, `success`/`failed`, `recent_requests[]`
(10-minute buckets), `last_refresh`.

Quota signals are upstream rate-limit headers that CPAMC captured on the
account's last request:
- **claude:** `Anthropic-Ratelimit-Unified-5h-Utilization`/`-Reset` and
  `-7d-Utilization`/`-Reset` (0–1 utilization, epoch reset), plus `-Status`
  (`allowed`, `allowed_warning`, …). These give the same session and weekly
  rings as today.
- **codex:** `X-Codex-Primary-Used-Percent`/`-Reset-At`/`-Window-Minutes` and
  `Secondary-*`. Window lengths vary by plan: Plus has a short primary window;
  Free shows a 43200-minute (30-day) primary with an empty secondary. Rings
  must be labelled from `Window-Minutes`, not assumed.
- **antigravity, xai, devin:** no quota signals. The only limit information is
  `cooldowns[]` (`reason: quota`, `retry_at`, per model).

Caveats:
- Header readings are observed on the last proxied request (`observed_at`);
  live profile probes below are polled separately. A passed reset does not
  establish that quota has refilled.
- `/v0/management/usage` returned an empty body; Home doesn't need it.
- Needs-attention candidates: `status` not `active`, `unavailable`, a
  non-empty `status_message`, auth refresh failures, proxy unreachable.
  `disabled` may be intentional (devin is currently disabled).

## Design decisions (2026-10-30)
- Layout: same 3-column, 2-row grid as today's Console (mockup A). Tile order:
  Claude, Codex, Antigrav, xAI.
- The two spare slots are for small data cards. First card: **System**, showing
  CPU, GPU and RAM as 0–100% (CPU is the total across all cores). It reuses the
  System page's existing telemetry (`psutil`; GPU on Windows only).
- Codex windows follow the live response. Missing windows render as `--`.
- Windows without percentages use dashed unknown rings. A measured empty
  window with a reset can show a cooldown; a cooldown alone does not prove zero.
- `×N` active account count beside the group name. Disabled accounts are
  excluded from totals and counts and never raise the danger icon.
- Danger icon: on the affected tile and in the header. Proxy unreachable shows
  a full overlay over the dimmed last values.

## Live usage per group via `POST /v0/management/api-call` (verified 2026-10-30)
Body: `{"auth_index", "method", "url", "header", "data"?}`. CPAMC substitutes the account's token for `$TOKEN$`. The upstream status and body come back in `status_code`/`body`. This gives fresh numbers without waiting for traffic, which is better than the observed headers.
- **claude:** `GET https://api.anthropic.com/api/oauth/usage`, headers `Authorization: Bearer $TOKEN$`, `anthropic-beta: oauth-2025-04-20`. Returns `five_hour`/`seven_day` `{utilization 0-100, resets_at ISO}`.
- **codex:** `GET https://chatgpt.com/backend-api/wham/usage`, headers `Authorization: Bearer $TOKEN$`, `User-Agent: codex_cli_rs/0.76.0`. Returns `rate_limit.primary_window`/`secondary_window` `{used_percent, limit_window_seconds, reset_at}`; the 5h window appears here even when the headers omitted it.
- **antigravity:** `retrieveUserQuotaSummary`, see T-031.
- **xai:** `GET https://cli-chat-proxy.grok.com/v1/billing?format=credits`, headers `Authorization: Bearer $TOKEN$`, `X-XAI-Token-Auth: xai-grok-cli`, `x-grok-client-version: 1.0.13` (older versions get 426). Returns the weekly period `end` (the reset) but no used/limit for this SuperGrok account: percent unknown, reset known.
Observed headers in auth-files remain the fallback.

For Claude, complete Anthropic quota headers can provide current readings while
an account is under a confirmed limit. The monitor waits until that window
resets, or longer if instructed by `Retry-After`. Other accounts continue
polling. See [health diagnostics](PROTOCOL.md#http-api) for retry status.
