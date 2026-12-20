# Device protocol and local API

The PC service collects usage data. The ESP32 renders the compact payload and acknowledges it; it does not query AI providers. Sources are [snapshot.py](../service/aimon/snapshot.py), [server.py](../service/aimon/server.py), [model.cpp](../firmware/AIUsageMonitor/model.cpp) and the [sketch](../firmware/AIUsageMonitor/AIUsageMonitor.ino).

## Serial framing

- 115200 baud, 8 data bits, no parity, 1 stop bit.
- Host sends one UTF-8 JSON object per newline; carriage returns are ignored.
- Firmware accepts payload version `v: 1`. Its receive line buffer is 4096 bytes, including the terminating null; oversized lines are discarded at the next newline.
- Valid payload: device replies `@ACK <seq>`. Parse/version failure: `@ERR parse failed (...)`; the last valid model is retained.
- Boot emits `@HELLO aimon-fw ...`, compiled display-pin diagnostics in `@SETUP ...`, and touch initialization status. The service logs status/ack messages.

Minimal illustrative payload, with synthetic measurements:

```json
{
  "v": 1,
  "seq": 42,
  "hm": "12:34",
  "ok": 1,
  "act": {"s": "idle"},
  "acc": [
    {
      "p": "CL1",
      "c": "d97757",
      "pl": "Pro",
      "age": 10,
      "st": 0,
      "rc": 0,
      "w": [
        {"l": "5h", "u": 25, "r": 3600},
        {"l": "7d", "u": 60, "r": 172800}
      ]
    }
  ]
}
```

`u` is percent **used** on the wire; console rings show `100 - u` remaining. `r` is seconds to reset, not an epoch timestamp. `r: 0` is due; `r: -1` is unavailable. `u: -1` means unknown, while `u: 0` is a real zero-used measurement.

## Payload fields

### MINT extension (T-009B contract)

Optional `mint` is `{ "sid":"18e0123456789abc", "n":1, "e":"content", "ttl":15000 }`.
`sid` is exactly 16 lowercase hex digits (durably allocated host session),
`n` is a positive uint32 loop revision, `e` is exactly content/happy/curious/
bored/sleepy/surprised/stressed, and `ttl` is an integer 1..15000 milliseconds
remaining at send time.
Firmware accepts only increasing `(sid,n)` identities, retaining the identity
after expiry; duplicates never extend a lease. A newer sid allows service restart.
Host startup commits `max(previous + 1, time_ns)` in user-local SQLite state
before publishing. Clock rollback therefore preserves ordering. Allocation,
corruption, lock timeout or uint64 exhaustion fails service startup closed.
See [state recovery and instance assumptions](SETUP.md#mint-session-state).
No identity survives device reboot; this is ordered local transport, not an
authenticated anti-replay protocol. Missing/invalid/replayed mint clears to
content immediately; malformed whole JSON leaves the current lease to expire.
Expiry uses device uptime even during disconnect or unrelated quota updates.
Observed expiry clears TTL permanently while retaining identity, preventing
resurrection after a full uint32 uptime cycle. The loop must observe expiry
before that cycle completes (normal loop cadence is 5ms).
Old firmware ignores mint; old service leaves new firmware neutral. Reconnect
serializes current state and remaining lease, never queued reactions. The
service bounds the complete UTF-8 JSON line to 4095 bytes excluding newline.

`POST /v1/mint/react?action=pet|play|nap` (empty body) queues one finite reaction.
Unknown/duplicate query fields or bodies return 400; same active/pending action
coalesces, another action while busy returns 429. No reaction extends an active
deadline. This route works with serial disabled and does not refresh sources.

| Field | Meaning |
| --- | --- |
| `v`, `seq`, `hm` | Protocol version, acknowledgement sequence, host local `HH:MM` |
| `ok`, `err` | Source collection status and optional short error summary |
| `act` | Activity: `s` run/idle/na, `p` provider label, `m` shortened model, `n` running count, `t` elapsed seconds |
| `acc` | Accounts: `p` name, `c` RGB hex, `pl` plan, `age` source age seconds, `st` stale flag, `x` unavailable reason, `rc` banked reset credits, `w` windows |
| `acc[].w[]` | `l` window label, `u` percent used, `r` seconds to reset |
| `hi` | Most depleted fresh measured window: `u`, `p`, `w` |
| `use` | Subscription API-price estimates: `c1` today cents, `c7` rolling seven-day cents; `i1`, `cr1`, `o1` token counts; `unp` unpriced flag; `h` 24 hourly cost buckets in cents |
| `byp` | Per-account estimated today cost: `p`, `c1` |
| `free` | Free-model history: `n` message/call records today, `t` tokens, optional most frequent `m` model |
| `nim` | Observed NIM free-history record count `n`; not a provider quota |
| `or` | Optional OpenRouter reported free used/limit `fu`/`fl`, daily spend `d` cents, budget `b` cents, age, or unavailable/error `x` |
| `mint` | Optional face expression lease, session/revision identity and remaining TTL; contract above |
| `bl` | Optional integer backlight PWM duty (0..255). Missing/invalid preserves the target; explicit zero is valid. Older firmware ignores it. Included even in the oversized-payload fallback. |
| `bl_ms` | Optional integer smoothing duration (0..60000 ms), accepted with valid `bl`. Missing/invalid retains the previous duration (boot default `BACKLIGHT_SMOOTHING_MS`, 1000). Linear interpolation from current duty to a changed target; 0 is instant. Repeated identical targets do not restart the ramp. |

The service emits at most three windows per account. Firmware stores at most four accounts and three windows each; the console intentionally shows three fixed slots and the 5h/7d labels. String fields have bounded buffers and may be truncated. See source for exact limits before extending the protocol.

## Cached values and time

The model merges by account name and window label. Missing/unknown measurements keep the last valid measurement, with source age and reset countdown advanced. Explicit numeric zero replaces a previous measurement, including zero banked reset credits. Missing accounts remain cached and stale. No cache survives power loss.

The firmware ages time using its uptime since payload receipt. The service computes countdowns from source reset timestamps. It wakes at future deadlines to reread local sources and otherwise polls normally. Neither side assumes that a deadline means quota refilled.

## Diagnostic commands

Commands are newline-terminated and begin with `!`:

| Command | Effect |
| --- | --- |
| `!HELLO` | Repeat firmware version, dimensions, framebuffer and pin diagnostics |
| `!NEXT` | Advance to the other view; reply `@VIEW next` |
| `!ROT n` | Set temporary rotation `n & 3`; reboot restores config |
| `!SHOT` | Render and dump the current framebuffer |

`!SHOT` replies `@SHOT <width> <height> 8\n`, followed by exactly `width * height` **binary RGB332 bytes**, then `\n@SHOTEND\n`. The three high bits are red, next three green, final two blue. Do not read image bytes with a text line parser. If no framebuffer is available, it replies `@ERR no framebuffer`. [screenshot.py](../scripts/screenshot.py) handles the binary framing and PNG encoding, while coordinating serial access with the service.

## HTTP API

Optional top-level payload field `warn` is the nonnegative advance reset warning in seconds (default service value 3600). Firmware suppresses the automatic Console/Details saver when a known window has remaining quota and its actual reset countdown is within this interval, including due windows. Reset countdowns are unchanged. Service Settings UI lives in Studio on port 8798: `GET /api/settings` returns allowlisted nonsecret persisted values/defaults; `POST /api/settings` validates and atomically merges those keys. Studio writes require JSON and a loopback Host with matching Origin/Referer scheme, host and port. See [Studio](STUDIO.md).

Default base URL: `http://127.0.0.1:8797`. JSON responses use `Cache-Control: no-store`.

| Method / path | Response / purpose |
| --- | --- |
| `GET /v1/device` | Compact device payload, same format as serial |
| `GET /v1/status` | Debugging state: account/window details, source timestamps/errors, activity and record counts |
| `GET /healthz` | Liveness, refresh timestamp, source errors, proxy quota rate limits, serial port/pause state, last push/ack and firmware hello |
| `POST /v1/serial/pause?seconds=N` | Release serial port; default 120 seconds, clamped to 1–900 |
| `POST /v1/serial/resume` | Resume serial operation |
| `POST /v1/mint/react?action=pet` | Loopback-only finite reaction; action pet/play/nap, empty body |

Unknown routes return 404, except POST requests with serial disabled return 409 after MINT route handling. MINT works in HTTP-only mode. There is no HTTP route to force a provider refresh. Health `ok: true` is service liveness; inspect `source_errors` and timestamps for data health.

`proxy_quota_rate_limits` is an object keyed by provider. Each entry gives the
number of active accounts with a reported rate limit (`accounts`) and the
earliest scheduled retry among them (`next_retry_at`, Unix seconds).
For Claude, when CPAMC's Anthropic headers show a rejected quota and a future
reset for the rejected window, the monitor reports that account until the reset.
If both windows are rejected, it uses the later reset. Until then it rechecks the
account every 15 minutes instead of every 5. If a recheck shows quota in every
rejected window (an early reset), the limit is cleared and normal polling
resumes, even while CPAMC's older headers still say rejected. An explicit longer
`Retry-After` from the quota endpoint still applies. The object contains no
account identifiers and is empty when no accounts have a reported rate limit.
For Claude accounts with complete Anthropic quota headers, a confirmed active
limit counts as a valid reading until reset. The quota age tracks the oldest
account that still needs a live reading, or zero if all limits are confirmed.

Example:

```powershell
Invoke-RestMethod http://127.0.0.1:8797/healthz
```

The API has **no authentication**. Keep it bound to localhost unless deliberately experimenting on a trusted LAN. Debugging responses and logs contain display names, model names, timestamps and paths/instance metadata; treat them as usage telemetry even though credentials and prompt bodies are excluded. Wi-Fi mode polls `/v1/device` and has not been hardware-tested.

## Proxy line (T-028)

A separate `{"t":"proxy",...}` line about every 3 s (account data re-polled every 5 s), parsed like `sys` (no `@ACK`). A malformed line leaves the last good data in place.

```json
{"t":"proxy","up":1,"age":12,"attn":0,"ts":1793380000,
 "g":[{"n":"Claude","c":2,"a":0,"ly":"r","p":[{"l":"Claude","w":[{"l":"5h","r":13,"z":1793384800},{"l":"7d","r":25,"z":1793509200}]}]},
      {"n":"Antigrav","c":2,"a":0,"ly":"m","p":[{"l":"Neon","w":[{"l":"5h","r":100,"z":0},{"l":"7d","r":50,"z":1793641450}]},{"l":"Argon","w":[{"l":"7d","r":50,"z":1793641450}]}]}]}
```

`up` proxy reachable, `age` seconds since the last good poll, `attn` global danger flag; per group `n` name, `c` active accounts, `a` danger flag, `ly` `r` (normal tile) or `m` (double-wide, one mini ring pair per pool), `p` pools (max 3) each with `w` windows (max 2; the first is the shorter and draws the outer ring). `r` is percent **remaining** 0-100 (-1 unknown), `z` the next reset epoch (0 none). At most 6 groups.

Quota freshness is separate from account-list/link freshness: `qa` is the oldest
successful quota observation age in seconds (`-1` unknown), and `qs` is 1 if any
visible group's quota is stale or the proxy is unreachable. Each group adds
`age` and `st` with the same quota-age and stale meanings. A failed probe marks
quota stale immediately and retains both the last good values and their original
observation time, including on authentication failure. Successful account-list
polls cannot clear it. Readings also become stale after 360 seconds without a
successful quota observation. Disabled accounts do not contribute. Only a
successful quota probe clears a failed-probe warning. Missing required buckets
are failed probes; explicitly disabled optional buckets may be skipped.
Profiles may mark a window `optional: true` when it is absent on supported plans
(for example a single-window Codex plan). Such windows are omitted rather than
turning an otherwise successful response stale; missing required windows still
fail the probe. Unknown/header-only groups remain explicitly unverified.

The display shows the current account count (for example `2/4`) for a partially
current group and `STALE` when no accounts are current. The `STALE quota` footer
still reports the oldest observation age. Fresh footers read `Quota <age>`. Ages
advance on-device even if serial stops, and loss of the proxy stream still gets
the existing red link warning. Legacy payloads without freshness fields retain
the prior footer. `/healthz` and `/v1/status` expose the safe proxy payload under
`proxy`; health `source_errors.cpamc` reports stale/unavailable quota independently
of USB acknowledgements. `ok` remains service liveness.

`ts` is an optional addition to the contract: the sender's current epoch. The ESP32 has no clock, so reset countdowns (`z - now`) show `--` unless `ts` is present. `tz` (optional, seconds) is the sender's local UTC offset including daylight saving; with `ts` it drives the header date and time (`Fri, Nov 6, 2026 9:27 AM`). Without `ts` the header clock is hidden; without `tz` it shows UTC.

Each window may include `q`, an array of `[remaining, reset_epoch]` pairs in the same anonymous account order across all windows and pools in a group. The first element corresponds to account 1, clockwise from the top; `-1` is unknown and reset `0` is unknown. Order follows CPAMC's opaque auth index and can change if accounts are added, removed, or reidentified. No identifiers are sent. `r` averages known values and `z` is the earliest future reset; neither implies a refill after a deadline. At most eight accounts have sector detail. To stay within the 4095-byte line limit the service may omit `q` for whole groups, starting at the end; firmware then renders the aggregate. Old payloads without `q` remain valid and older firmware ignores it.

`qc` is the number of accounts with current quota in a group. `qf` is a bitmask in
`q` order, with bit 0 for account 1, and is present for up to eight accounts.
Cached sectors use muted colors. Each window uses current accounts for `r` when
available and adds `st: 1` when the percentage uses cached readings only. `z` is
the earliest future reset across all accounts, cached or current: a reported
deadline stays true until it passes, so a cached account's sooner reset is never
hidden. Cached accounts still generate reset notices, drawn muted. Older firmware
ignores `qc`, `qf`, and window-level `st`.

A group may include `rc`, an array of banked manual limit resets per account in the same order as `q` (`-1` unknown, at most eight). The service fills it from a profile's `reset_credits` path (Codex: `rate_limit_reset_credits.available_count`). `wham/usage` reports counts only. On the `proxy` line (`g[].rx`), the service adds the soonest expiry per account as epoch seconds (`0` unknown), read from Codex `wham/rate-limit-reset-credits`. Older firmware ignores it.

Claude uses the same `rc`/`rx` fields. Its read-only usage request adds
`cedar_ember=1`, then parses the `cedar_ember` inventory: sum positive
`resets_left` for usable, unpaused, unexpired grants and report the earliest known
`ends_at`. Missing/unreadable inventory is `rc=-1`, never zero. An explicit
ineligible response with an empty grants list is known zero. Grant identifiers,
redemption handles and `next_grant_id` are never forwarded or stored. No reset
is consumed. Reference: [T3's read-only parser](https://github.com/pingdotgg/t3code/blob/main/apps/server/src/provider/claudeResetCredits.ts).

The Messages card puts nearest known reset-credit expiry first; within 24 hours
it shows a white `expires <duration>`. If rows overflow, `RESETS +N` preserves
the first real account/expiry row. An expired cached credit prompts `check` /
`expiry passed` until a refreshed inventory arrives. Unknown inventory shows
`Unavailable` instead of claiming no credits. A known expiry remains visible even
if another grant for that account lacks an expiry.

In grid quota rows, known non-expired 5h reset ETAs become white at 30 minutes or
less (including the exact 1800-second boundary). Percentages and rings keep
their existing colors; unknown and past deadlines stay muted. Weekly highlighting
is unchanged. CPAMC setup and callback behavior: [login notes](CPAMC_LOGIN.md).
