# Catchup ledger (2026-11-13)

## Proxy reset countdowns show a later reset (2026-12-19)
- [x] Trace the missed resets: cached accounts were left out of the window reset (`z`) and the burn pile, and over-limit Claude readings (utilization above 1.0) were discarded as invalid.
- [x] Use every account's future reset for `z`, list cached accounts muted in the burn pile, count over-limit Claude as 0% left, and log failed probes. Regression tests fail on the old code and pass now.
- [x] Recheck rejected Claude accounts every 15 minutes so an early reset clears the limit before the reported deadline.
- [x] Built and flashed the personal profile, restarted the service, and matched every countdown on the display to the live provider resets. A fed frame with a cached account showed its muted burn pile row.
- [ ] Observe a live early clear (`cpamc.limit_lifted_early`) the next time a Claude account is rejected; so far only tests exercise it.

## Claude quota goes stale overnight (2026-12-04)
- [x] Capture the live failure and trace each Claude account through the retry and reset paths. Two accounts could return quota, one had an invalid refresh token, and one returned HTTP 429 on the standard quota endpoint.
- [x] Reproduce the stale aggregate at the source boundary and use current accounts for the live totals. The replay went from 19% to the current 75%. Four focused checks passed, including recovery and a cached-only window.
- [x] Flash the ESP32 and reload the installed service. Health showed current quota for all three enabled Claude accounts and both Codex accounts. Inspected the physical Proxy capture and verified a fresh COM6 acknowledgment.
- [x] Confirm the first unattended quota refresh after restart. All three enabled Claude accounts refreshed at five minutes, the oldest observation was nine seconds old, and COM6 had just acknowledged a push.
- [ ] Verify the next overnight cycle from `/healthz` before restarting. Compare enabled and current account counts, the oldest quota observation, and recorded retry deadlines.

## Confirmed Claude quotas on the display (2026-12-02)
- [x] Use Anthropic's confirmed exhausted windows as quota data while probes are deferred.
- [x] Verify both reset types and expiry with focused checks. Live health shows four Claude accounts as current, and the physical display shows 41% short-window and 16% weekly remaining with a green quota indicator.
- [ ] Observe the first live probe after the confirmed 10:20 p.m. Toronto reset. Use `/healthz` to check the deferred count and quota freshness.

## Claude quota reset scheduling (2026-12-02)
- [x] Use CPAMC's exhausted Claude window reset times to defer quota probes, including after restart.
- [x] Verify short and weekly resets, healthy-account polling, and the live retry deadlines. Live health reports two deferred Claude accounts and the next retry at 10:20 p.m. Toronto time. Confirmed COM6 acknowledgments and inspected the display capture.

## Display incident follow-up (2026-12-02)
- [x] Keep the USB retry deadline fixed while waiting. Verify recovery after a failed open and after a serial write error with a simulated clock.
- [x] Check newly introduced history for new refs. Verify the attribution check against the existing remote and preserve the full-history audit.
- [x] Report affected account counts and retry deadlines in health status. Verify the provider summary and health response with offline fixtures.
- [x] Reload at the 6 p.m. retry window. Live health reports one rate-limited Claude account and a retry around 7 p.m. Toronto time. Confirm fresh COM6 acknowledgments and inspect the live Proxy page capture.

## Claude quota refresh (2026-12-02)
- [x] Compare the Antigravity change with the Claude polling path and check the four Claude quota responses.
- [x] Honor the upstream retry time per account while retaining the last successful observation during polling.
- [x] Verify the deferred retry and recovery with a focused regression check. Restart the scheduled service and confirm the live rate-limit event, COM6 acknowledgments and the Proxy page.
- Superseded by the confirmed quota fallback above. During initial diagnosis the quota endpoint returned HTTP 429 and the tile still showed stale.

## Antigravity quota calls off by default (2026-12-01)
- [x] Audit which Google endpoints the display calls (read-only quota only; duplicate Console + Proxy checks).
- [x] Owner chose option 1: no Google calls. `antigravity_enabled` defaults to false and gates the Proxy direct group too (`5e0a811`).
- [x] Hide the T3 Antigravity cache tile on the Console unconditionally (`dbbc643`).
- [x] Fix the 3 stale `T3LimitsTests` fixtures; full suite 113/113; live service restarted and verified (no `antigravity.probe` after restart, no Antigrav in `/healthz` or `/v1/status`).

## Active T3 Antigravity instance tracking (2026-11-29)
- [x] Diagnose why switching to a new T3 `antigravity` provider kept showing the disabled instance's legacy `acp_token.json`.
- [x] Track only enabled T3 `antigravity` instances (`sha256(instanceId)`), prefer `antigravity-oauth-token` without OAuth refresh, omit when all disabled, and align `USER_AGENT` for Console 7d (`ab6b906`).
- [x] Verify with unit tests (32/32 targeted, 108/111 full suite), live service restart, `/healthz`, `/v1/status`, and `build/check-active-antigrav.png`.

Resolved 2026-12-01 (fixtures now register their instances): 3 pre-existing errors in `service/tests/test_service.py` (`T3LimitsTests`: `test_reset_credits`, `test_missing_limits_is_unavailable_not_zero`, `test_unsupported_reason_is_kept`) remain from commit `f16e5bb` (`providerInstances` cache filtering); left untouched to keep `ab6b906` scoped.

## AI Usage Monitor launcher ownership (2026-11-29)
- [x] Confirm the live standalone monitor and the scheduled task's duplicate bind failures.
- [x] Route installed-service lifecycle commands through Task Scheduler and document how Stop affects the watchdog.
- [x] Move the running monitor to its task and verify Start, Stop, Restart, watchdog, and ESP32 acknowledgment.

The tray launcher reused the running task, Stop disabled it and released port
8797, and Start and Restart brought it back with a fresh COM6 acknowledgment.
At the 01:00 watchdog tick Task Scheduler recorded `0x800710E0` under `IgnoreNew`.
The same process kept serving HTTP 200, with one listener and no new bind error.
The no-task direct launcher was checked with mocked Windows calls.

## Service kill and watchdog (2026-11-23)
- [x] Find why the service stopped (wildcard python kill by another session's subagent)
- [x] Watchdog trigger in `service.ps1 install`, re-registered, forced-kill test passed (298 s)
- [x] Shared PID-only kill rule, synced and verified on magi
- [x] Merge my-setup into main, delete it locally and on origin

## Session wrapup (2026-11-22)

- [x] Reconcile installed display freshness, Claude resets/ETA, callback bridge
  and supported Neon configuration with reviewed artifacts and live health.
- [x] Enforce owner-preferred Neon on both suitable lanes (model-router532c6c3);
 49 targeted routing/trust checks passed, scope/exhaustion guards preserved.
- [x] Confirm no open PRs and shared instances In sync. Record retrospective:
  start with supported setup, restart stale client connections, and distinguish
  connection/structural checks from real quota/model readiness.
- [x] Push completed wrapup commits using the authorized branch and guards:
  my-setup published; public privacy and attribution guards passed. Private
  router/policy/retrospective commits also pushed; unrelated shared edits preserved.

Open validation limits are documented, not hidden: no real OAuth login performed,
one accepted Neon organic output so far, fifth-output checkpoint pending, spend
UNKNOWN because exact-session lookup did not match. Prior backlog below preserved.

## Neon workload failure investigation (2026-11-22)

- [x] Extract safe captured request structure and source evidence.
- [x] Isolate endpoint, streaming, tool, prompt-size and output-budget differences with bounded synthetic probes.
- [x] Apply supported isolated client setup, verify actual tool use, and document limits.

Owner redirected the approach to documented setup over continued reverse
engineering. Official Codex config supports model_instructions_file. P-Gemini
shared the same home/default model with P-Codex; now isolated with Gemini default,
normal Responses provider, existing authentication and a neutral opening persona,
preserving remaining operating/safety instructions. P-Codex remains unchanged.
Real Neon tool-agent verification T-037 accepted after parent Sol artifact/activity
review: Neon read the ticket, created scripts/check_neon_setup.py through
apply_patch, executed it and obtained exit0. Parent positive rerun passed and a
missing-home check returned exit1 without exposing secrets. One nonblocking
review correction renamed a structural 'rules_intact' flag to 'rules_present'
and clarified it cannot prove semantics or live availability. No broader suite
or firmware build was needed for this read-only configuration checker.
The first validation reused the existing pre-change Codex connection and still
sent old instructions. Stopped that idle provider process (not P-Codex) so the
second validation loads a fresh client. No further synthetic sweeps after the
owner's correction; configuration and real-task checks only.
First organic-output checkpoint: accepted bounded mechanical work; several
PowerShell quoting/patch invocation attempts preceded success. No implementation
rescue was needed, beyond the parent's output-label clarification. Keep ordinary
independent review on subsequent Neon tasks; one success is not promotion or a
claim of lasting reliability. Earlier request sweeps were excessive; the owner's
documented-setup correction is recorded in lessons. No new proxy server or
model-request rewrite was added for Neon.

## Reset credits, short 5h ETA and CPAMC setup (2026-11-22)

- [x] Verify Claude banked-reset count/expiry sources without consuming a reset.
- [x] Make known 5h reset ETAs white at 0..1800 seconds; inspect boundary frames.
- [x] Test exact Neon medium agent route, diagnose 429/update relevance and callback authority.
- [x] Review, build/flash and verify supported changes; record findings and limits.

Claude's read-only usage request needs cedar_ember=1. Four live accounts returned
eligible:false and an empty grants list; counts currently zero. Wired parser to
rc/rx with unknown=-1, no identifiers and no consumption. Known earliest expiry
stays visible even if another grant lacks a date. The Messages card sorts expiry,
preserves its first account row under overflow and shows white near-expiry text.
Unknown inventory says Unavailable; expired cached inventory prompts check.

Verification: 11 parser +18 freshness/integration +2 prior credit checks passed.
Built/flashed with hash verification; initial COM6 busy resolved by stopping the
service during flashing and restarting afterward. Inspected real framebuffer
fixtures at30m white,31m muted,unknown muted,expired muted; six-credit overflow
showed the earliest Claude expiry with +5 in the heading. Restored healthy live
feed with Claude rc=[0,0,0,0]. Evidence: build/reset-eta-*.png and build/reset-eta-
{build,flash}.log. Sonnet parser independently reviewed/refined by parent Sol;
Sonnet static UI/integration review found0 Important; nits addressed where useful.

Neon exact-medium tiny chat succeeded on CPAMC8.1.0 and8.1.1, but an organic ETA
agent task failed429 before code, and one post-update parser task also failed429.
Proxy logs show upstream RESOURCE_EXHAUSTED. No quality pass and no repeated
probes. Official existing updater installed8.1.1 after a temporary replacement
PermissionError; authenticated backend/UI checks passed, updater now current.
No credentials, billing or provider redirects changed. Router/pilot receipts
record failures and established-model rescue separately; usage costs UNKNOWN.

Claude/Codex callback investigation confirmed a hardcoded127.0.0.1 final management
hop while CPAMC listens only on Tailscale. Installed a loopback-only callback
bridge as a limited-user headless logon task. Only the two fixed callback paths
are forwarded; no management API, client auth/cookies, redirects, query logging
or code storage. Offline fake-upstream tests and local health/listener checks
verify forwarding; no real account login was initiated. Another-device browser
still uses the management page's callback-URL input. Details: docs/CPAMC_LOGIN.md.

Reflection: tiny replies did not predict the full Responses/tool workload. Two
bounded owner-requested pilots were enough to establish continued unavailability;
no output means no code-quality verdict. Delegated parser/bridge implementation
and reviews; coordinator retained architecture, small review fixes and runtime
verification. Native read-only discovery was unavailable (unknown model) and
completed inline. No public push, release or new provider account action.

## Quota stale warning fix / Neon pilot (2026-11-22)

- [x] Implement separate successful-quota age and failed/overdue status with focused offline regressions (Neon attempt failed 429; coordinator implemented).
- [x] Review collector patch; add visible group STALE, quota-age footer, and proxy health/status.
- [x] Verify failure and recovery on hardware; build/flash, capture and inspect frames; record pilot review and outcome.

Outcome: 16 focused freshness tests and 13 existing Proxy tests passed. Original
two-hour-old cached-value repro now warns. Independent Sonnet and native reviews
caught optional-plan handling and per-account parser exception isolation; both
were corrected and covered. The final suggestion to exempt unprobeable sources
was declined: unknown quota must remain visibly unverified. Daily-only Antigravity
authority is intentional; a different endpoint must not hide a failed refresh.

Firmware built with the personal profile, flashed with hash verification, and
service restarted. Inspected landscape/portrait failure frames and recovered/live
frames. An offline failure using real anonymous display values yielded qa=900,
qs=1 and STALE badges; recovery yielded qa=0, qs=0 with identical quota values.
Live health reports actual quota age independently of account polls and USB ACKs.
One framebuffer transfer was short; recapture with a settle interval succeeded.
Evidence: build/quota-stale-landscape.png, quota-stale-portrait.png,
quota-recovered.png, quota-live-final.png and quota-freshness-{build,flash}.log.

Neon pilot: exact medium agent route failed at T3's retry limit with HTTP 429,
before patch/reply/tool execution. No model code exists to review and no quality
pass is claimed. Availability attempt recorded (BLOCKED), exact raw IDs retained
locally, missing usage/serving settings UNKNOWN. Coordinator rescue and review
disposition recorded separately; global pilot notes/availability overlay updated.
No retry loops, credentials changed, release/tag or public push. Temporary
verification and small review fixes stayed inline; firmware was delegated and
two independent reviews were used. Reflection: a tiny high-route reply proves
neither the exact medium route nor sustained tool-agent readiness.


## Antigravity live check (2026-11-22)

- [x] Capture the running display and USB/service baseline without restarting it.
- [x] Compare daily-endpoint quota and CPAMC cooldowns per account; observe at least twelve minutes of refreshes and USB acknowledgements.
- [x] Capture the final framebuffer and record results and any unresolved limits.

Result: 720 seconds, 25 samples, zero unplanned failures. One expected serial
pause during the midpoint screenshot made the strict harness exit 1; its only
failed sample has paused=true. USB ACK age otherwise stayed at or below 4.8s.
Three per-account quota-probe rounds succeeded; four distinct direct-collector
check timestamps were observed. Additional daily-only snapshots returned 200
for both accounts, with no cooldowns. Initial, midpoint and final framebuffers
were inspected: Neon 5h/7d 100%, shared Claude 5h 100% / 7d 75%, Argon 7d 100%.
The reported ten-minute outage did not recur during this observation window.

Checks completed while observing: real Neon and Argon requests returned HTTP 200
and the requested reply. Fresh daily-endpoint readings matched the framebuffer;
the tiny request usage appeared upstream but rounds to 100% on the display.
The monitor's local API key returned 401; the existing Codex proxy key succeeded.
Quota collection uses the separate working management key. No credentials changed.

Reliability finding: an offline reproduction of a failed live quota probe with
two-hour-old cached 100% quota still produces proxy up=1, age=0, attn=0 after
successful account-list polling. Health/ACK success alone cannot prove fresh
Proxy quota. Independent read-only review confirmed this and the possibility
of falling back from daily to a primary endpoint with different quota.
This is a demonstrated diagnostic gap, not a reproduced live ten-minute outage.
Production code and firmware remain unchanged for this requested live check.
Evidence scripts and redacted results are local under build/antigravity-* and
build/check_*; no full suite, build or flash was needed. Temporary check scripts
were kept inline because they only collect bounded diagnostic evidence; the
quota reliability review was delegated independently.


## Contributor attribution cleanup (2026-11-21)

- [x] Inspect live GitHub contributors and historical attribution: API lists only
  the owner, but 124 reachable commits contain AI co-author trailers.
- [x] Install commit and push checks, preserving the existing public push guard.
- [x] Verify rejection of AI credits and acceptance of human credits.
- [x] Prepare a separate clean-history branch and prove file trees unchanged.
- [x] Obtain explicit approval and publish with an exact force-with-lease.
  Align local main and my-setup with the clean history.

Verification: the installed commit-msg hook rejected the AI fixture (exit 1)
and accepted a human fixture (exit 0). The push handler rejected the original
history and accepted the cleaned 207-commit history; chained-hook stdin and
failure propagation passed. Reinstallation preserved the original public push
guard. The attribution-only variant has an identical tree; all rewritten objects were
verified. Doctor passed required checks. No firmware build, flash, or application
suite was run because this change only affects Git metadata and safeguards.

Publication: owner approved on 2026-11-21. Replaced remote main with cleaned
history using an exact force-with-lease; both push guards passed. GitHub's
attribution workflow passed on the published head, and the contributor API
lists only the owner. Original refs are backed up in the local ignored bundle
`build/attribution-before.bundle`.
- [x] Retag (owner approved): all 27 tags moved to their clean twins, AI
  trailers removed from tag messages, and the 18 published tags force-pushed with
  exact leases. Remote tags match local; 6 releases remain attached. Backup:
  `build/tags-before-retag.bundle`.
Other clones must resync before contributing; the history audit rejects an
incoming branch that restores AI credits.
The publication privacy check found historical machine paths in setup notes
and a current scheduled-task description. A second prepared branch redacts
those paths; its current-file diff was limited to that description. This
privacy-safe variant passed the publication guard and is the published history.
Wrap-up: no open PRs, successful attribution CI on 2ffac7a. Current handoff is
HANDOFF.md; release tags since moved to the clean history.
- [x] Consolidate (owner request): the owner checkout keeps only `main`.
  Deleted my-setup and the attribution-* branches after confirming their work
  was on main. Published the 9 local-only tags, so all 27 match GitHub.
  Attribution CI passed on 1af529d.

Sources: HANDOFF.md, tasks/lessons.md, .tickets/*, `gh issue list` (none open), TODO/FIXME grep (none), `git worktree list`, live CPAMC `auth-files` (read-only). No DECISIONS.md exists; GOALS.md and docs hold no answers for the owner items below.

## auto
| # | Item | Source | Result |
|---|---|---|---|
| A1 | Remove the stale `t3/*` worktrees and branches (was O10) | todo O10 | Done. 28 of 29 branches were merged (ancestor of `main`, or every commit subject is on `main`); `t3/optional-pages-screensaver` is a superseded Oct 23 draft that is still on `origin`. Before removal: bundle of all 29 branches plus 13 uncommitted-diff patches saved to a sibling backup folder (bundle verified; deleted 2026-11-13 on the owner's say-so). Only `main` remains. |
| A2 | Confirm GPM's CPAMC priority changes | HANDOFF 2026-11-10/11-12 | Done (read-only). Every active account has a priority: Antigravity 20/10, Claude 40/30/20/10, Codex 20/10, xAI 10. |
| A3 | Unit test for `cpamc.load_base` (env > `.cpamc.env` > default) | HANDOFF 2026-11-12 | Done: `ProxyAddressTests` in `service/tests/test_service.py`. Compiles; not run (deferred). |
| A4 | `add-card.md` small-model gap test (was B5) | HANDOFF 2026-11-06 | Done. Haiku followed steps 1-4 in an isolated worktree; build ok (34% flash), not flashed. Gaps fixed in `add-card.md` (prerequisites line, ~20-line model card, full two-row sample, `build ok` is not the last line, missing-profile hint) and `customise-safely.md` step 3 (exit 0 check, art warnings expected, unchanged copy valid). Test worktree removed. |
| A5 | Add 5-minute watchdog trigger to `scripts/cpamc-callback-bridge.ps1` and disable `allow_reuse_address` on Windows in `service/aimon/server.py` and `scripts/cpamc_callback_bridge.py` | Catchup 2026-11-27 (live duplicate `aimon` + dead bridge) | Done. Re-installed callback bridge with 2 triggers (`AtLogOn` + 5m watchdog); restarted `aimon` via scheduled task; verified both ports (`8797`, `8317`) reject duplicate binds (`WSAEADDRINUSE 10048`) and report live health (`Claude c=4`, `Codex c=2`, `Antigrav c=2`, `COM6` connected). |

## Dropped (stale notes, checked)
- HEALTH hook still probing `127.0.0.1:8317`: already fixed. `~/.agents/model-router/scripts/doctor.py` probes the Tailscale address (Home Repo catchup 2026-11-12).
- O6 P-Gemini default model: the 2026-11-10 handoff verified P-Gemini working on `gemini-3.8-flash-high`; that config lives outside this repo.

## owner
None.

## Answered 2026-11-27 (see GOALS.md "Owner answers")
- O13 decided: keep one personal Antigravity account in T3 (the second account; quota back ~12-03). No Gemini API key for now, no second T3 Antigravity instance, no switching accounts when quota runs out. The suspended account's appeal is still pending; revisit only when the owner reports its outcome.
- O4 closed: all four Claude accounts probe cleanly; no parser investigation needed.
- O9 closed: keep Console Antigrav card as is (T3's stored Google login, 5h-only); Proxy home page already shows CPAMC numbers.

## Answered 2026-11-13 (see GOALS.md "Owner answers")
- O1 keep the account count; O2 no next provider (T-033 closed).
- O3 done: Gemini Flash ran the README setup prompt on a clean clone up to the build (build ok, doctor all OK on `my-setup`; flash, service and logon task skipped). Its 7 gaps are fixed: proxy setup (`.cpamc.env`) in SETUP.md and the prompt, arduino-cli via Arduino IDE 2, board confirmation asked, System/companion map to `pages`, doctor FAIL on `main` documented as expected, doctor now checks Python packages.
- O5 done: any quota left shows at least 1% (`cpamc._pct`, commit `4d6bb60`, service restarted); `ProxyPercentTests` added, not run.
- O7 done: README trimmed (commit `15f753a`).
- O8 policy: patches ship on `main` with no tag; minor versions get a tag and a release. No release needed now.
- O11 no change. O12 done: both backup folders deleted (all art verified present in `assets/`) and the remote draft branch deleted.

## blocked
| # | Item | Blocker |
|---|---|---|
| B1 | Updates tab update-available and conflict panels untested | needs the next minor release (patches carry no tag) |
| B2 | Resize recipe on a non-320x240 board | needs that hardware |
| B6 | Backlog tickets T-018 audio visualizer, T-019 stock ticker, T-026 weather, T-008/T-009 MINT | feature work the owner has not scheduled |

## Assumptions
- No frontload questions: every auto item was specified by the repo notes.
- Testing rule: no suites run; `ProxyAddressTests`, `ProxyCooldownTests` and `ProxyResetCreditTests` are written and unrun.
- Owner rule "deleting merged worktrees is never an ask" covers the worktree cleanup. The backup bundle and the remote draft branch were later deleted on the owner's say-so (O12).
- The add-card test stops at the build: flashing would replace the owner's running firmware with a test card.
