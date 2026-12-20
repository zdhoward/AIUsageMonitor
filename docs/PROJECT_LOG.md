# Project log

## 2026-12-19: Proxy countdowns show the soonest real reset

- The owner missed resets because tile countdowns and the burn pile showed a later reset. Accounts with cached percentages were excluded from `z` and from reset notices, and the soonest-resetting account was often cached. One trigger was an over-limit Claude reading (utilization above 1.0) rejected as invalid; silent probe failures were another.
- `z` now covers every account's future reset, cached accounts appear muted in the burn pile, over-limit Claude counts as 0% left, and failed or incomplete probes are logged. Rejected Claude accounts are rechecked every 15 minutes, and a recheck that shows quota clears the limit early. This reverses the Dec 4 exclusion of cached readings from reset notices.
- 54 focused service tests pass; the new regressions fail on the previous code. Built and flashed the personal profile (firmware 1.16.0), restarted the service, and matched every displayed countdown to the live provider resets. Commits `19c578e` and `fc1590d`.

## 2026-12-04: Keep live Proxy quota usable during account failures

- Reproduced stale Claude readings caused by upstream quota access failures, with Codex and COM6 still healthy. Cached exhausted accounts diluted the live total and could contribute reset notices.
- Use current observations for each aggregate when available and retain cached sector values. Replay showed 75% current instead of the mixed 19%, and rejoined recovered accounts automatically. A window with only cached readings remains visible without generating a reset notice.
- Built and flashed the personal profile, restarted the scheduled service, inspected the physical display, and verified an unattended five-minute refresh across all three enabled Claude accounts. One Claude account was disabled in CPAMC by verification time. Overnight behavior is still unobserved.

## 2026-12-02: USB reconnect and Claude Proxy quota

- Fixed a serial retry loop that postponed reconnects indefinitely while waiting (`5ff1562`). Verified failed open and failed write recovery with a simulated clock and confirmed live COM6 acknowledgments after deployment.
- Use Anthropic's confirmed quota headers while affected Claude accounts wait for their reset. Honor `Retry-After` and expose anonymous per-provider retry deadlines in health status. Verified short and weekly limit handling with focused checks. Live capture showed four Claude accounts, 41% of the short window and 16% of the weekly window remaining, with the green freshness indicator.
- New-ref attribution checks now exclude commits already reachable on the destination (`dc91eca`). Verified a real push and confirmed the manual full-history audit still catches historical violations. Service-only deployment and hook changes. No release tag or firmware flash.

## 2026-12-01: Antigravity quota calls off by default

- Audit: the display only called read-only quota endpoints (`fetchAvailableModels`, `retrieveUserQuotaSummary` on `daily-cloudcode-pa`, fallback `cloudcode-pa`), but the Console reader and the Proxy home each probed separately (~3 calls per 5 min) with the agy user agent.
- Owner decision: no Google calls with agy's login, to avoid another suspension. `antigravity_enabled` now defaults to `false` and also gates `CpamcSource` direct T3-login groups (`5e0a811`). The T3 `antigravity` cache tile is always hidden on the Console (`dbbc643`).
- Fixed 3 stale `T3LimitsTests` fixtures from `f16e5bb`. Full suite 113/113; live restart verified no probes and no Antigrav in `/healthz` or `/v1/status`. Service-only; no firmware flash or release tag.

## 2026-11-29: Active T3 Antigravity instance tracking

- Switching to a new T3 `antigravity` provider instance left the display reading a stale legacy `acp_token.json` from the disabled first instance because `agy 1.5.20` stores `antigravity-oauth-token` under `sha256(instanceId)` without OAuth client credentials.
- Updated `service/aimon/sources/antigravity.py` and `service/aimon/sources/cpamc.py` (`ab6b906`) so both Proxy (`"direct": "t3"`, ignoring CPAMC Antigravity auth files) and Console resolve only enabled T3 `antigravity` instances, prefer `antigravity-oauth-token` without attempting OAuth refresh, omit Antigrav cleanly when all instances are disabled, and align `USER_AGENT` (`antigravity/hub/2.34.0 windows/amd64`) so Console also receives 7d alongside 5h.
- Verified with 32/32 targeted Antigravity + Proxy freshness tests (full suite 108/111; 3 pre-existing `T3LimitsTests` fixture errors from `f16e5bb` untouched), live service restart, `/healthz`, `/v1/status`, and display capture `build/check-active-antigrav.png`. Owner decision: stay on one active T3 Antigravity provider at a time and switch manually when exhausted.

## 2026-11-29: One launcher for AI Usage Monitor

- The tray could start a standalone monitor, leaving Task Scheduler to attempt a duplicate start every five minutes. The second process hit `WinError 10048` on port 8797. Both paths now use the scheduled task when installed (`00a7e46`).
- Verified the tray's launcher commands, a single listener across the next watchdog tick, HTTP 200, and fresh acknowledgments on COM6. Intentional Stop disables the task until the next Start. Windows records a skipped watchdog launch as `0x800710E0` while the monitor is running.

## 2026-11-27: Callback bridge watchdog, Windows single-instance bind, and O4/O9 closure

- Diagnosed Antigravity `x1` drop (CPAMC auto-disabled the second account after upstream `403` during failover) and local Claude OAuth `127.0.0.1:8317` callback failure (the **CPAMC Callback Bridge** task had stayed down since the 2026-11-22 outside kill).
- Added a 5-minute repeating watchdog trigger (`IgnoreNew`) to `scripts/cpamc-callback-bridge.ps1` and disabled `allow_reuse_address` on Windows in `service/aimon/server.py` and `scripts/cpamc_callback_bridge.py` (`18fbf3c`) so neither service can bind duplicate listeners on ports `8797`/`8317`.
- Re-installed the callback bridge, restarted `AI Usage Monitor (aimon)` cleanly (removing a duplicate `pythonw -m aimon` process), and verified port exclusivity (`WSAEADDRINUSE 10048`) and live health (`Claude c=4`, `Codex c=2`, `Antigrav c=2`, `COM6` connected).
- Closed owner items `O4` and `O9` (keep Console Antigrav card as is) in `tasks/todo.md`, `GOALS.md`, and `HANDOFF.md` (`934943d`).

## 2026-11-26: Filter T3 proxies off Console and restore Antigrav x2

- Re-enabled the second `antigravity` auth file in CPAMC (`Antigrav x2`, `PROXY (8)`).
- Filtered T3 proxy instances (`*_BASE_URL` env overrides) and orphaned/disabled cache files out of `service/aimon/sources/t3_limits.py` (`f16e5bb`) so Console shows only direct accounts (`Claude`, `Antigrav`).
- Restarted `aimon` (also removing a duplicate background instance), rebooted the ESP32 to clear RAM-retained stale tiles, and verified both live pages via screenshots.

## 2026-11-23: Service kill traced, watchdog added

- The service stopped at 18:58 on 11-22 with no error: another project's subagent
  killed every `python*` process. Traced through agent transcripts (UTC stamps).
- `service.ps1 install` now adds a 5-minute watchdog trigger; a forced-kill test
  recovered in 298 s. Shared PID-only kill rule added and synced to magi.
- my-setup merged into main and deleted; the owner wants completed work on main.

## 2026-11-22: Session wrapup

- Reconciled completed display/collector, callback and Neon setup work. No open
  PRs; shared instances In sync; installed service, serial and callback bridge
  healthy. Reused unchanged build/frame/test evidence rather than rerunning suites.
- Owner preference now drives eligible implementation/mechanical Neon routing,
  retaining trust and exhaustion gates;49 targeted router checks passed.
- Retrospective: documented setup before broad probe sweeps; refresh cached
  provider processes after config changes; verify real work before clearing
  availability, then remove stale blocking prose. No measured cost/savings claim.
- Real OAuth login and longer-term Neon reliability remain unverified; the next
  model-quality checkpoint is after five reviewed organic outputs. Prior backlog
  remains unscheduled. No new tag/release or direct main-branch modification.
- Publication complete: my-setup pushed after privacy and attribution guards;
  private routing, availability, outcome and retrospective commits pushed too.
  Unrelated uncommitted shared-root work was preserved.

## 2026-11-22: Supported Neon client setup verified

- Followed owner's correction toward official Codex custom-provider configuration.
  Isolated P-Gemini, set Gemini default and documented instruction-file override,
  preserved other provider config, endpoint/auth and remaining operating rules.
- Restarted cached P-Gemini client; Neon completed real file/tool work and ran
  its read-only setup checker successfully. Parent independently reviewed artifact
  and activity, positive/negative checks and clarified one output label.
- First organic output accepted; prior failures retained, availability marker
  cleared, no broad promotion or cost claims. Current details: docs/CPAMC_LOGIN.md.

## 2026-11-22: Claude reset inventory, ETA and callbacks

- Added opt-in read-only Claude reset grants to rc/rx; known no grants on four
  accounts, unknown distinct from zero. Prioritized nearest expiry and preserved
  the first reminder under overflow. Grid5h ETA is white within30m inclusive.
- Eleven parser,18 integration/freshness,2 prior credit checks passed; built and
  flashed with boundary/unknown/expired and multi-credit framebuffer evidence.
- Updated official CPAMC8.1.1 with verified updater/health. Tiny Neon medium chat
  works, full tool-agent still429 before patches; two attempts recorded blocked,
  no code-quality claim. Established Sonnet parser and parent integration reviewed.
- Confirmed hardcoded loopback final callback versus Tailscale listener. Installed
  narrow loopback-only Claude/Codex callback bridge, no provider redirect changes;
  eleven fake-upstream checks and real local health/listener checks passed.
  Real account login remains an owner action, not part of the validation.

## 2026-11-22: Truthful quota freshness

- Separated quota observation age from account polling; failed/overdue probes
  retain readings with STALE badges, quota-age footer and health/status warning.
- Independent reviews caught optional-plan and parser-isolation defects, fixed
  before deployment. Sixteen focused freshness and thirteen existing Proxy tests
  passed. Built/flashed and inspected landscape, portrait, failure and recovery.
- Requested Neon medium pilot failed HTTP 429 before a patch. Recorded blocked
  availability, no quality pass; coordinator completed collector, native worker
  firmware, with independent reviews. No release or public publication.

## 2026-11-21: Contributor attribution cleanup

- Removed 124 AI co-author trailers from published main after owner approval,
  using an exact force-with-lease. Original refs backed up locally, and
  human identities and dates remain intact.
- Follow-up: moved all 27 release tags onto the clean history and removed AI
  trailers from two tag messages. Force-pushed the 18 published tags with exact
  leases. v1.2.0-v1.4.2, previously unpublished, were then pushed too. Old
  tags are in the ignored `build/tags-before-retag.bundle`; GitHub releases
  stay attached.
- Owner checkout consolidated to `main` only (the owner is upstream; the
  my-setup flow is for end users). The side branches were deleted after their
  work was confirmed on main.
- Added scripts/attribution_guard.py, installed commit-message and push guards,
  preserved/chained the public privacy hook, and added GitHub's full-history
  Contributor attribution workflow. Other clones must resync and install hooks.
- Publication guard found older machine paths in setup notes and the scheduled
  task description. Prepared a sanitized history; current behavior is unchanged.
- Verified 210 commits on main, both push guards, dirty/clean push handling,
  AI/human commit-message fixtures, chained-hook stdin/failure propagation,
  doctor and successful CI. GitHub's contributor API lists only the owner.
  Published completion notes at 2ffac7a; no app suite/build/flash or release tag.
- Wrap-up: no open PRs; handoff and task ledger reconciled. Earlier backlog
  remains. Retro applied a full-history privacy preflight to the recipe; shell
  fallback was already verified. Exact serving identity/cost remain unverified;
  no router change or model promotion is supported by this session.

## 2026-11-21: Antigravity endpoint, Neon pool, live-quota rotation

- Cause of drifting Antigravity numbers: the profile read Google's primary quota endpoint, but CPAMC serves Antigravity through `daily-cloudcode-pa`, which reports a different quota (first account Claude/GPT weekly 49% there vs 64% on the primary) and is the only one that lists Neon. Profile now reads daily first.
- The first multi-tile pool is now labelled **Neon**: it is the shared Gemini Models bucket (Gemini 4 Neon, Gemini 4 Hydrogen, Gemini 3.8 Flash). Neon has no separate quota.
- A spent bucket (Google drops `remainingFraction`) now reads 0% instead of `--`; a missing profile bucket logs `cpamc.window_missing`.
- Rotation (GPM tool `cpa_reset_priority.py`, outside this repo): ranks from live CPAMC quota instead of last-request headers, Antigravity by Claude/GPT weekly (owner choice), any 0% window or quota cooldown last; task now hourly. First runs: all 8 accounts `src=live`.
- Evidence: capture `build/neon-check.png` (Neon 100/100, Claude 7d 75%, Argon 100%). No firmware change (labels come from the service). Tests not run (deferred).

## 2026-11-13: Catchup (worktree cleanup, recipe gap test)

- Removed all 29 stale `t3/*` worktrees and local branches; 28 were merged into `main`. After the owner's go-ahead, the superseded draft branch was deleted from `origin` and both sibling backup folders were deleted, once every art file was confirmed present in `assets/`.
- Confirmed (read-only) that every active CPAMC account has a priority after the GPM job ran.
- Added `ProxyAddressTests` (`CPAMC_URL` precedence); compiles, not run (deferred).
- Haiku followed `docs/recipes/add-card.md` steps 1-4 to a green build (not flashed). Fixed the gaps it hit: a prerequisites line, the model-card length, a full two-row sample, a position-neutral `build ok` check, the missing-profile hint, and the `profile_gen` check in `customise-safely.md`. A Sonnet review confirmed the sample matches `ui.cpp`.
- The public push guard rejected an intermediate commit that held a local drive path; the unpushed commits were squashed before pushing. Firmware untouched (1.16.0).
- Owner answers: keep the account count (T-033 closed), no next provider, patch fixes ship on `main` untagged (minor versions get a tag and release; recorded in GOALS.md), Flash/Claude cooldowns unchanged.
- Any quota left now shows at least 1%; only a true 0 is a cooldown (`ProxyPercentTests`, not run). Service restarted.
- Gemini Flash dry-ran the README setup prompt on a clean clone to a green build (no flash). Fixed its 7 gaps in README, SETUP.md (new "Proxy view" section for `.cpamc.env`), customise-safely.md and `doctor.ps1` (Python package check, verified live).
- The push guard caught an account name in HANDOFF; it was amended out before pushing.

## 2026-11-11: Proxy refresh rate and manual-reset expiry dates

- Owner reported the Proxy page not updating enough. CPAMC account poll 30 s to 5 s (`ACCOUNTS_EVERY_S`), proxy serial line 10 s to 3 s; live quota probes stay at 5 min.
- Owner saw manual reset expiry dates in the CPAMC dashboard. Source: Codex `wham/rate-limit-reset-credits` (read-only GET via CPAMC `api-call`; never `/consume`). Service sends the soonest `expires_at` per account as `g[].rx`; firmware shows `expires M/D` under the Messages card reset row. The earlier "no source exists" conclusion was wrong: it only checked `wham/usage`.
- Flashed to COM6, service restarted, capture `build/manual-reset-expiry.png`. Tests not run. Open: `screenshot.py --show` lacks `proxy`; only the soonest expiry per account is shown; firmware version not bumped.

## 2026-11-10: P-Gemini check and Argon cooldown fix

- Owner saw no P-Gemini usage on the display. Verified P-Gemini works (CPAMC log: `gemini-3.8-flash-high` served by the first Antigravity account), but Google's `retrieveUserQuotaSummary` and `fetchAvailableModels` both report Flash at 100% remaining on both accounts, so the display is faithful to a flat source. Argon was also 100% there while CPAMC held 429 `quota` cooldowns on `gemini-4-argon-high` for both accounts (owner confirmed 0%).
- Fix (service only): `cpamc.apply_cooldowns` plus profile key `cooldown_pools` (`{"argon": "argon"}` in `antigravity.json`) zero a pool while a quota cooldown is active. Service restarted; capture `build/argon-cooldown.png` shows Argon 7d 0%. Added `ProxyCooldownTests` (not run, deferred). Firmware untouched (1.16.0).
- Open: Flash stays 100% unless CPAMC reports a Flash cooldown; add models to `cooldown_pools` if wanted. Alternative: show CPAMC per-account request counts.

## 2026-11-07: Catchup and T-033 polish

- Inventoried all open items into `tasks/todo.md` (3 auto, 9 owner, 6 blocked). Fixed T-033.1 (Antigrav multi-tile `7d` line clipped: rings now shrink with tile height) and T-033.3 (weekly-only pools draw only the inner ring), flashed to COM6, capture `build/t033-fix.png`. Added `ProxyResetCreditTests`; a `tz` test already existed. Tests not run (deferred). Firmware version still 1.16.0.

## 2026-11-06: Safe-update flow, agent guide and Studio Updates tab

- Added `AGENTS.md` (rules for any AI agent; `CLAUDE.md` and `GEMINI.md` point to it), `docs/recipes/` (customise safely, update, add a card, add a scene, add a data source, fit another screen size) and `scripts/doctor.ps1` (branch, upstream, secrets, config, tools; `-Maintainer` allows `main`). Decision: users keep a local clone with a `my-setup` branch and their own profile, `main` mirrors upstream, and updates are `merge main` into the branch. No fork needed; stash rejected because it turns into conflicts mid-change.
- README setup prompt gained a Step 0 for the branch flow, plus an update prompt. Resize decision: stretch header, footer and cards to the screen and lay content out inside them; scenes and city art stay authored at 320x240.
- Scene Studio **Updates** tab (`studio/updater.py`, `studio/web/updates.js`): check, conflict preview by trial merge, update with a backup tag, abort-and-hand-to-agent on conflict, flash and service restart, undo.
- Fixes: backup tag left behind by failed updates; first character lost in the dirty-file list; no test covered the proxy `tz`, now added. Docs updated: SETUP, STUDIO, CONTRIBUTING, TEST_REPORT, README, update recipe.
- Tests run this session: service 56 OK, Studio 29 OK, third-party check PASS. Released as v1.17.0 at the owner's request; no firmware change, so `FW_VERSION` stays 1.16.0.

## 2026-11-06: v1.16.0 release

- Messages card UI pass (large rows, colour headings, even spacing). Proxy header now shows local date and time from `ts` plus a new `tz` offset sent by the service. Manual-reset expiry dates are unavailable from any source we can read (Codex `wham/usage` and T3's cache give counts only). Released as v1.16.0; tests deferred.
- README rewritten for discovery: plain pitch, what-you-need, an AI-agent setup prompt that asks all questions first then automates install/flash/verify, and customisation starter prompts. The prompt has not been run end to end.

## 2026-11-03: Proxy Messages card

- Added MESSAGES card (24HR BURN PILE calls to action, MANUAL RESETS from Codex banked reset credits). Owner trimmed it to calls to action only; reset dates are unavailable from the API, so counts only. Tests deferred.

## 2026-11-02: v1.15.0 public release wrap-up

- Owner accepted sector spacing and authorized public release. Version firmware as v1.15.0; reconcile Proxy Home status, ticket index/T-033 version item, README, test report and handoff. Publish source and the inspected dashboard framebuffer; retain existing binary-distribution restriction.
- No open PRs. Production build/USB capture evidence is recorded in the release notes; tests remain deferred under the owner's testing schedule. Layout polish, high-account/failure-state acceptance and weather remain backlog.

## 2026-11-02: Wider account sector gaps

- Increased the gap between account sectors from 4 to 10 degrees so each account's arc endpoints are easier to distinguish, including the inner weekly ring.

## 2026-11-02: Deploy account sectors and clear recovered warnings

- Flashed the built sector-ring firmware to the connected display and restarted the collector. Live polling reports two Codex accounts and no account warning after successful probes.
- A successful current quota probe supersedes stale proxy account error metadata; failed probes retain quota without claiming current health, and authentication failures still warn. USB framebuffer captured at `build/multi-account-live.png`. Automated tests remain deferred to sprint end.

## 2026-11-02: Proxy account sectors

- Live CPAMC discovery and per-account probes returned both Codex accounts; pooling discarded their distinction and incorrectly inferred a refill after a reset. Preserve anonymous ordered readings and reset epochs, evict removed accounts from cache, and draw equal account sectors in each pool while retaining group figures and upcoming timers.
- Default production firmware build passed (`build/multi-account-build.log`); live proxy payload reported two known 5h and 7d Codex readings, 832 bytes. Automated tests deferred to the owner's sprint-end phase. New dashboard framebuffer and hardware acceptance remain pending; no flash was authorized.

## 2026-10-28: final session wrap-up

- Reconciled release/installed versions, T-020 delivered items, T-026 planning-only state and remaining acceptance/licensing backlog. Handoff records published v1.14.1 plus installed firmware v1.14.0; no open PRs and main synchronized before close. Existing validation reused for docs-only close.
- Retrospective recorded evidence-first licensing, service-validator unit checks and bounded output guidance in the project handoff. Gemini Flash handled bounded implementation/review with independent fallback; coordinator rework and total paid cost remain UNKNOWN. No promotion/savings claim or global instruction edits.

## 2026-10-28: weather and daylight roadmap

- Owner requested a real Weather view and optional local-weather/daylight synchronization for parallax scenes. Recorded T-026 as planning only: shared private location, provider-neutral cached conditions, independent scene weather/daylight/backlight controls and staged implementation.
- Open-Meteo is a candidate, not selected; current free-endpoint noncommercial and attribution terms require deployment review. Reuse the existing solar cache, keep slow weather requests off quota/serial paths, preserve manual/random modes and honest offline status. No API enabled, subscription accepted, code changed or tests needed for the plan.

## 2026-10-28: v1.14.1 third-party notices and animated showcase

- Audited vendored code, declared dependencies and scene sources. Preserved Grobot MIT and pinned MIT snapshots for termflix/sysc-Go/matrix. Confirmed Ansimuz Miami/Cyberpunk CC0 using downloaded license PDFs and official storefront evidence. PixelPatterns remains unverified; no blanket source/binary clearance claimed.
- Removed Neon Pulse 8 from tracking without deleting the local copy; all downloaded palette JSON stays ignored and usable by Studio. Added bounded optional acquisition, declared-inventory checker and source/binary distribution checklist. Old public history/tags unchanged.
- Prepared five-scene 12-second README native-preview GIF and optional CC0 archive: 16 referenced PNGs, three original license PDFs and README. No personal art directory, unverified palette/tiles or compiled firmware packaged. Production rendering/archive inspection, syntax, inventory check and independent review pass; automated tests deferred. Firmware remains v1.14.0.
- Published `0e71e0e`, tag/release v1.14.1 and optional `cc0-scenes.zip` after public guard PASS. Archive uploaded (2,539,834 bytes); readme animation committed. Scoped rights/remaining gaps are documented, not blanket compliance certification.

## 2026-10-28: v1.14.0 Studio and public release

- Implemented T-020 items 1–3: dedicated service Settings, generator sky-control suppression, clearer section titles. Settings writes preserve private/unknown keys atomically. All Studio POST routes enforce JSON and matching loopback origin/port; errors omit filesystem paths. Corrected brightness units/ranges during review.
- Owner accepts wake/reset behavior and display appearance; Argon exhaustion is owner-reported, not measured by the app. Future features remain on backlog. Owner authorized release tests and public publication.
- 49 service and 20 Studio tests pass. Browser save/reload, revert/navigation and sky-control visibility pass; desktop/narrow layouts inspected. One old Windows epoch fixture corrected. Production Default build uses 583,987 bytes flash / 88,616 bytes static RAM; COM6 hash-verified v1.14.0 flash and live ACKs confirmed.
- New public Studio/procedural and four live display screenshots reviewed; Settings uses isolated public defaults. README, Studio guide, protocol/test report and release notes updated. Gemini Flash implemented/spec-reviewed; independent free-review fallback PASS after Beam quota exhaustion. Cost UNKNOWN; T-024 routing shadow omitted, no savings claim.
- Published `9411540` and v1.14.0 to the public repository with GitHub release. Guard first flagged synthetic test-key text; replaced with a short fixture and amended the unpushed commit; 20 Studio tests and guard passed again. No bypass or credentials published.

## 2026-10-28: faster quota refresh and advance reset warnings

- Split collection into a 2-second lightweight quota/activity pass and the existing 10-second heavy transcript/OpenCode pass. Heavy metrics are carried over between heavy passes, transcript directory discovery is cached for 30 seconds (first walk immediate, appends still read at once, removals/truncation safe), and usage/cost aggregates are cached by snapshot identity and local hour/day boundary so serial heartbeats no longer rebuild them. Intervals are clamped away from zero; Antigravity and OpenRouter keep their own cadences.
- Serial pushes are now also requested immediately (coalesced, same port owner) when quota measurements, reset deadlines or activity state change; age/countdown-only changes rely on the unchanged 5-second heartbeat. The Codex rate-limit merge publishes fresh `Account` copies instead of mutating an already published snapshot.
- Added a bounded rotating local transition log at `logs/quota_history.jsonl`: identity/source/time/window/used/deadline only, written solely on change, with `drop_before_reset` flagging a drop ahead of the previous deadline. Failures are logged and ignored.
- Added `reset_warning_s` (default 3600) and a compact `warn` payload field; firmware keeps Console/Details awake when a known window still has quota and resets within that interval (due included). Countdowns, visuals and layout are untouched; absent `warn` preserves due-only behaviour.
- Production Default build for v1.13.0 passed: 583,987 bytes flash / 88,616 bytes static RAM (`build/t023-installed-build.log`). Service restarted; live payload reports ok=1, warn=3600, five accounts and three cost accounts, with serial ACKs. Initial request timed out during startup loading, then recovered. Automated tests remain deferred to the owner's sprint-end phase; timed near-reset wake remains pending. A transition whose preceding value was never observed is not recorded; history writes retry with a 60-second backoff after failure.
- DeepSeek implemented; Beam and Gemini Flash reviewed. Coordinator corrected inverted health status, cost-account key access, malformed/nonfinite quota handling and history retry behavior before installation. Syntax/scope checks passed; cost UNKNOWN. Routing shadow `277dc6c5-c330-40d1-91e3-16e1577a59a5`: local-jev timeout, Laya abstained. Public push remains pending owner publication approval under GOALS.
- v1.13.0 flashed on COM6 with hash verification (`build/t023-flash.log`); live firmware greeting and ACKs confirmed. Coordinator inspected `build/t023-live.png`: all five cards and countdowns render normally; Argon remains unknown as before. First capture showed startup waiting; second confirmed normal data. This verifies delivery/rendering, not the timed pre-reset wake trigger.

## 2026-10-27: session wrap-up

- Reconciled current README, ticket and handoff with installed source/layout, 60-second idle and weekly countdown emphasis. Exact Argon collection, Gemini weekly availability and testing-phase acceptance remain open; no new release/version tag while that milestone is incomplete.
- No open PRs to merge. Production build/flash/framebuffer evidence reused; automated tests remain deferred. Main changes committed locally; public push awaits owner approval per GOALS.md. See HANDOFF.md for continuation and review limitations.

## 2026-10-27: weekly reset countdown emphasis

- Owner requested white text when a 7d reset is less than a day away. Grid countdown uses white for known future resets below 86400 seconds, computed from the same elapsed time as its caption; other countdown states remain muted. Ring/percentage colours are unchanged.
- Antigrav weekly remains unknown because the corrected Gemini endpoint has no weeklyQuotaInfo; the removed weekly reading belonged to Claude/GPT shared quota. No substitute reading was introduced.
- Default production build passed (584,055 bytes flash / 88,608 bytes static RAM). Automated tests remain deferred; current live weekly deadlines exceed a day, so the white state needs acceptance during the owner's testing phase.
- COM6 flash hash verified; coordinator inspected the live framebuffer at `build/weekly-white-live.png` (normal countdown state, no deadlines below a day). Build/flash logs: `build/weekly-white-build.log`, `build/weekly-white-flash.log`.

## 2026-10-25: v1.11.1 due quota keeps dashboards awake

- A known quota below 100% used with a passed reset deadline now prevents automatic saving and wakes an active saver, keeping available usage visible. Unknown values and exhausted quotas do not block saving.
- Default-profile production build passed: 583,159 bytes flash and 87,984 bytes static RAM. Flashed COM6 with hash verification. Automated tests remain deferred to the owner's sprint-end phase.
- Wrap-up: recorded accepted behavior, refreshed handoff/ticket baseline and retained direct due-trigger acceptance. Inspected live captures (normal saver, then restored Console); no qualifying due state was present. No open PRs to merge. Session retrospective logged; no shared policy changes or pending approvals.

## 2026-10-24: daylight brightness installed

- Owner authorized paid Codex low effort after bounded free attempts failed. Corrected API vocabulary/UTC handling, startup failure, cache/ramp logic, runtime configuration and firmware interpolation; added Windows timezone dependency and setup guide.
- Production build passed at 420,143 bytes flash / 29,808 bytes static RAM. Runtime import, live API and temporary HTTP startup/shutdown passed; final source inspection completed. Original independent free review identified rejected-patch blockers; final review was coordinator inspection.
- Flashed COM6 with hash verification and restarted main service. Live health reports the owner's city night duty 40, 1000ms smoothing, nine cached dates, no brightness errors and resumed serial ACKs. Evidence in `build/t011-*`; physical calibration and broader acceptance pending. Automated tests deferred; no release/tag or push.

## 2026-10-24: daylight brightness implementation blocked

- Specified PC-owned SunriseSunset.io scheduling for the owner's city with configurable levels, centred fades, caching and ESP PWM updates in T-011.
- First free route exhausted quota; fallback returned a patch and claimed build/syntax success. Runtime import fails on a missing function; source inspection found incompatible API status values and incomplete configuration/transition behavior. Preserved worker patch without integrating or flashing it.
- Two implementation attempts consumed; correction waits for fresh owner authorization under model-router. Independent review fallback pending. Automated tests deferred to owner testing phase; routing cost UNKNOWN.

## 2026-10-23: per-view idle screensaver

- Owner authorized paid low-effort implementation after both free workers hit usage limits. Enabled 30-second idle saving for Console/Details with separate enable, timeout and usage-wake settings; Face/Images remain exempt.
- Screensaver is automatic presentation state, removed from navigation and pagination. Tap wakes the original view. Explicit measurement comparison ignores heartbeat, clocks, countdowns, source age and MINT updates; changes restart the idle interval.
- Production build passed at 419,663 bytes flash / 29,760 bytes static RAM; COM6 flash hash verified. Automated tests deferred to owner sprint end; acceptance cases retained in SCREENSAVER.md. Free independent review unavailable; coordinator source inspection completed. Device framebuffer evidence recorded in T-010.
- Wrap-up reconciled current behavior and open acceptance in GOALS.md, T-008, HANDOFF.md and TEST_REPORT.md. Local `main` remains 31 commits ahead of origin; no open PRs or new tag. Untracked `assets/` preserved.

## 2026-10-23: Grobot MINT implementation

- Owner selected a simple Grobot-based full-screen face and authorized paid Codex low-effort slices after two free routes returned no patch. Integrated seven blending emotions, independent blink/gaze/mouth/sweat and pinned MIT adaptation.
- Added PC-owned gradual mood, finite pet/play/nap API, optional default-off Windows CPU/RAM hysteresis, and additive expiring serial state through the existing port owner. Review caught restart ordering after clock rollback and full-uptime-wrap lease resurrection; both corrected and independently reviewed.
- Worker production builds and Python syntax checks passed; final worker firmware is 418,659 bytes flash and 29,000 bytes static RAM. Tests remain deferred to owner sprint end. Hardware evidence is being collected separately; no release or performance claim follows from build success.
- Device capture exposed missing mouth. Rectangle rendering alone did not fix it; corrected unsigned delta negation before exponential blending. Final build: 418,663 bytes flash / 29,000 bytes static RAM; COM6 flash hash verified and current service resumed ACKs. Happy/idle framebuffers now show eyes and mouth. Sustained motion and broader acceptance remain pending; no tag/push.

## 2026-10-23: visual-pages session handoff

- Reconciled stale handoff, ticket index, README and setup instructions with implemented T-008A. T-008 is partially implemented; B–L remain follow-up work.
- Recorded five-page COM6 flash/captures, source review, invalid independent visual review, portrait footer limitation and outstanding physical touch check. Tests deferred; no push/tag.

## 2026-10-23: default visual-page slice installed

- After owner-authorized free-model corrections, source review passed and main production build succeeded. Integrated five default-on entries and build-time validation, preserving a concurrent local footer-spacing fix.
- Flashed COM6 with hash verification; captured all five pages plus portrait Console and serial navigation wrap. Service resumed ACKs; restored landscape Console. Captures live under `docs/img/T-008A-*`.
- T-008A is a development slice, not full T-008 completion: automatic saver/MINT/scenes/assets remain pending. Physical tap acceptance is outstanding; portrait footer source age truncation is documented. Tests deferred; no push or release tag.

## 2026-10-23: first visual-pages implementation attempt

- Scoped T-008A and delegated to free routes. DeepSeek quota was exhausted; LiteLLM free-coder returned a patch with passing production build and scope checks.
- Independent free-review rejected header formatting and navigation/preview layout defects. Preserved patch in worker checkout `t3-c3af3620`; did not integrate or flash. T-008A records exact blockers and next corrections. Remaining implementation waits at the bounded routing limit.

## 2026-10-23: visual-pages plan review

- Reviewed T-008 against local main `60c67f2`, T-001/prototype `ed6355a`, firmware/service code and protocol/configuration/research docs. Main still has two views; installed prototype provenance is unconfirmed because flash records differ.
- Split delivery into dependent tickets with measurement gates, a navigable Screensaver preview independent of automatic activation, and PC-owned MINT through the existing serial service.
- Kept all available pages default-on and activation off; deferred extra asset importers/heavier rendering until tiny on-device probes justify them. Planning only: no implementation, tests, flash or push.

## 2026-10-23: visual pages implementation plan

- Consolidated optional navigation/screensaver requirements, PC-driven MINT, procedural scene ideas, and the future image/animation workflow into T-008 for Sol 6.1 review.
- Confirmed the existing newline-delimited JSON serial path is owned by the PC service; the separate bare CPU/RAM bridge sample would conflict and is excluded from the plan.
- Kept implementation details open and split delivery into reviewable slices; no firmware implementation was started.

## 2026-10-23: procedural screensaver scene research

- Added the MINT digital-pet concept: layered behavior, animation, rendering, and optional PC telemetry; noted serial-protocol and malformed-bridge questions before implementation.
- Recorded starfield, synthwave tiny-world, and ambient liquid concepts as optional procedural renderers, separate from the image conversion pipeline.
- Distinguished the liquid sketch's spring-surface impacts from the requested gradual fill and threshold-triggered self-drain cycle; outlined a simple staged prototype.
- Checked full-screen RGB565 buffer sizes and estimated the 40 MHz SPI transfer floor; 30 FPS remains unverified and requires on-device measurement.
- Added a small candidate implementation and validation plan without changing firmware or selecting unresolved design details.

## 2026-10-23: image and animation workflow research

- Recorded a source-backed recommendation to author separate named frames plus metadata and convert them offline to a compact ESP32 format; sprite sheets remain an import/packing option when mapped by metadata.
- Captured the board's framebuffer, flash-partition, and no-PSRAM constraints, and documented the current research boundary: procedural companion and placeholder only, no asset pipeline decision.
- Verified Aseprite export capabilities and LVGL GIF memory/filesystem requirements against primary documentation. The free routing shadow timed out; the research worker produced no draft, so the coordinator checked the sources directly.

## 2026-10-22: public documentation preview

- Owner selected MIT and local preparation only. Added license, safe example config and pinned pyserial dependency. GitHub stays private; no push, visibility change or release.
- Reworked README around the actual v1.4.2 framebuffer; added fresh-machine setup, implemented GPIO/power/bus details, serial/API reference and contribution guide. Removed current hardware identifiers/personal paths; preserved history and documented older MAC/path entries for owner review.
- Clarified that deadline refresh rereads local data, optional OpenRouter access reads an existing key, and framebuffer evidence does not verify physical viewing comfort. Updated handoff, test baseline and ticket/goal status. Firmware remains v1.4.2; no new firmware release is implied.
- Validation: 44 local documentation targets resolve, example settings load with localhost/115200 baud/OpenRouter disabled, CLI help confirms install syntax, installed library versions match the guide. Reused unchanged firmware build/flash/capture and 22-test baseline. No clean-machine install or new board verification claimed.
- Routing: hosted DeepSeek hit free quota; local Qwen produced no edits before cancellation. Coordinator completed documentation. Shadow run `94914ea8-9729-4c44-86c9-6899ccf6d2bb` recorded timeouts from both advisory backends; no independent model review claimed.
- Final integrated Gitleaks scan: 26 `main` commits through `3700cd0`, no leaks, exit 0. GitHub is still private with unchanged last-push time; local work remains unpushed. Advisory routing review has insufficient evaluation evidence for promotion; routing labels remain pending rather than treating fallback completion as proof of the cheapest lane.

## 2026-10-22: public GitHub release and session wrap-up

- At the user's direction, pushed documentation commits through `a7f2dd7`, changed `zdhoward/AIUsageMonitor` from private to public, and set the project description/topics. Verified remote visibility and branch synchronization; no open PRs.
- History contains an old board MAC address and local Windows paths. This was disclosed in the release checklist before the user requested public visibility. History was preserved; Gitleaks found no leaks across 26 mainline commits through `3700cd0`, and the final `a7f2dd7` release record was separately scanned staged. Current public docs omit those historical identifiers.
- Updated handoff, goals, ticket index and release record to reflect the completed public state. Firmware remains v1.4.2; no docs-only tag or new firmware release.
- Wrap-up check: previously green firmware build/flash/framebuffer and 22 service tests remain the applicable implementation baseline. Documentation checks found 44 valid local links and loaded the example config; final current docs-only edits do not warrant another firmware/test run. GitHub is public and no mergeable PRs are open.
- Retro: deterministic publication, doc and status checks used scripts/CLI (right); free DeepSeek exhausted quota and local Qwen timeout required coordinator completion (right fallback after observed failures). No independent doc review. No new shared rule or tool proposed; routing notes remain recorded in model-router. Advisory shadow evaluation remains insufficient for promotion.

## 2026-10-22: v1.4.2 reset readability

- Move console rings up 6px and use bright font 2 reset captions instead of muted font 1, for reading beneath a monitor.
- Wake the collector at upcoming reset deadlines; continue normal polling if the cached deadline remains due. This rereads T3's cache and transcripts, not provider endpoints; provider refresh still belongs to T3.
- Validation: 22 service tests pass; firmware built and flashed to COM6. Inspected `docs/img/v1.4.2-rings.png`: all six larger captions fit within their cards. Service restarted with deadline scheduling.

## 2026-10-22: session wrap-up

- User accepted v1.4.1. Reconciled handoff, ticket status and current docs; recorded final UI decisions in GOALS.md and removed superseded guidance from current-facing docs.
- Service healthy; 22 service tests pass; reused the green firmware build and final framebuffer. No open PRs to merge. Local commits/tags remain unpushed; retained partial worker checkouts.
- Retro: early paid implementation missed the routing preference; later delegation worked until quota/transport failures. Repeated intention-only worker results require a behavior/diff check, and unavailable routes should be suppressed instead of retried. See shared retro log for placement audit and applied routing improvement.

## 2026-10-22: v1.4.1 shared ring headings

- Grouped client count with the title; Session/Weekly column headings align with ring centers. Ring captions now show only reset countdowns, due, or unavailable. Cleared the data area below provider titles for future use.
- Delegated free-coder again returned only an intention and a version edit. Parent completed this small renderer adjustment locally; build and framebuffer inspection, no extra tests. Do not rely on this lane's terminal status as evidence of completion.

## 2026-10-22: v1.4.0 quota rings

- Replaced console bars and duplicate large values with Session/Weekly rings, exact remaining percentages centered, and muted S/W reset-table rows under provider names. Weekly stays yellow; session follows capacity thresholds. Landscape default and two-view navigation remain.
- Free-coder left a partial patch; the local Qwen continuation timed out before responding. Parent completed the two bounded renderer fixes (12-o'clock arc origin and portrait table spacing) and docs locally rather than restarting implementation. Runtime framebuffer inspection verifies the final layout.
- Local GPT-OSS review also produced no response/tool activity and was cancelled after three minutes. Parent reviewed the renderer and flashed frame directly. Empty-ring track contrast was raised after RGB332 inspection; no independent review pass is claimed.

## 2026-10-22: v1.3.4 weekly bar color

- Weekly bar fills are always yellow so they are distinct at a glance. Session bars and numeric warning colors retain their existing thresholds. Small renderer-only change performed inline; build/flash and framebuffer check, no extra tests.

## 2026-10-22: v1.3.3 separate quota bars

- Session (5h) is now always first, with weekly (7d) in its own bar underneath. Each has an independent percentage, color, and explicitly labeled reset countdown; missing windows stay unknown. Kept landscape default and exactly two views.
- OpenCode DeepSeek implemented; local Ollama GPT-OSS reviewed after Beam's free quota was exhausted and the configured LiteLLM review model was absent. Build and scoped verification passed; parent checks the flashed framebuffer. No test suite expansion.

## 2026-10-22: v1.3.2 landscape redraw

- Framebuffer inspection after flashing landscape caught startup pixels at the right edge. Clear the explicit rotated canvas dimensions rather than the TFT base class's screen extent.

## 2026-10-22: v1.3.1 landscape default

- Corrected the default to rotation 1 (320×240 landscape). The final UI instructions superseded the earlier portrait request; firmware and current UI docs now agree. This is a small configuration fix performed inline, followed by build/flash and a framebuffer capture.

## 2026-10-22: v1.3.0 final two-view console

- User clarified exactly two views: original details and one status console. Removed the extra generated account pages; the two-entry render registry remains easy to extend later.
- Applied the supplied instrument-panel design: dark palette, fixed Claude A / Claude B / Codex rows, urgent measured quota prominent, separate secondary quota, resets, source age and visible stale status. Rotation 0 stays the portrait default; layout adapts to orientation. Brightness and warning thresholds are configurable.
- Free OpenCode DeepSeek implemented the final UI and cache fixes; free Beam reviewed it. Existing 22 service tests and ESP32 build pass; no expanded test suite. Parent integrates and flashes, with framebuffer screenshots as render evidence.
- Cached sections survive missing data; valid zeros replace old values, including reset credits. Retained-window countdowns age correctly and cached OpenRouter numbers remain visible during source errors.

## 2026-10-22: v1.2.0 display refresh

- Retain measured quota percentages through stale/missing readings and passed reset deadlines; keep readings bright during connection loss. Reset deadlines do not imply a refill. Cache is in device RAM, not flash.
- Default to rotation 0, traditional landscape left edge up, for the clockwise portrait remount.
- Add a glanceable overview, generated account focus pages, and the detailed dashboard. Whole-screen CST820 tap/release cycles views. Bars ease toward new readings; numeric percentages stay exact.
- Keep UI tuning in `ui.cpp` and document extension points in `docs/UI.md` / `docs/UI_HANDOFF.md` for a later Claude pass. No additional provider calls or libraries.
- User prefers practical runtime validation over an expanded suite. Existing 22 service tests pass; firmware build and framebuffer checks are used. Physical touch, orientation, and viewing distance remain user acceptance checks.

## 2026-10-21: v1.1.0

- **Show quota left by default** (`SHOW_REMAINING 1`, user preference), keeping "used" as a config option. Colours stay keyed to usage so red always means "nearly out", whichever number is shown.
- **Reset credits** come from T3's cache (`usageLimits.resetCredits.availableCount`, the same count T3 shows next to **Use reset**). They are sent only when above 0 and shown as `Pro (Nx reset)`.
- Done inline rather than delegated: three small edits, and the firmware half needed the device loop.

## 2026-10-21: v1.0.0

- **Hardware identified before any code.**
  - Every sketch in `Documents/Arduino` targets an ESP32-2432S024 (ILI9341 + CST820) with the same TFT_eSPI pins.
  - esptool confirmed an ESP32-D0WD-V3 behind a CH340 on COM6.
  - The old flash (TickrTrackr/tests) was overwritten without a backup, at your direction.
- **Quota data comes from T3's provider caches** (`~/.t3/caches/*.json` → `usageLimits`), not T3's API. The RPC needs a paired session, which would change T3 auth state. The caches hold exactly what Usage → Limits shows, and T3 refreshes them about every 5 min.
- **No direct calls to Anthropic or OpenAI usage endpoints.** That would need reading OAuth tokens. Codex logs already carry `rate_limits` per token event, so Codex limits are near-live without any token.
- **Tokens and cost come from local transcripts** (Claude JSONL, Codex rollouts), read incrementally, and are priced with T3's own rate table. The display labels them as estimates.
- **Free models: OpenCode DB.** The LiteLLM proxy has no spend database and its logs have no timestamps, so OpenCode's history is the record. OpenRouter's `/api/v1/key` adds the free-request allowance (x/50/day) at no quota cost.
- **USB serial instead of Wi-Fi.** The PC is on Ethernet with a Public firewall profile, and Wi-Fi would need credentials in firmware plus a firewall rule. The device is always on USB, so the service stays on localhost. Wi-Fi remains an opt-in compile flag.
- **Port 8797:** 8787 was already used by another local Python service.
- **Rotation 2 default:** derived from TFT_eSPI's ILI9341 MADCTL table relative to your landscape `setRotation(1)` (see HARDWARE.md).
- **Screenshots from the frame buffer** (`!SHOT`) are used as on-device render evidence, rather than turning on the webcam without asking.
- **TFT pins as build flags** (`USER_SETUP_LOADED`), so the shared library's `User_Setup.h` stays untouched.
- **Autostart** is a per-user logon scheduled task, mirroring how model-router starts LiteLLM.

## 2026-10-24 — Image/GIF playback and synthwave city scene

- **Offline conversion, not on-device decoding:** `scripts/asset_convert.py` turns GIF/PNG/Aseprite into RLE RGB332 C++ data; the ESP32 only blits. Keeps heap flat (238 KB free) and assets small (~21 KB total).
- **Aseprite is the art format** for scenes (layers + tags); the generated `assets_gen.*` are committed so builds don't need Aseprite.
- **Hybrid city scene:** static art from Aseprite, life in code (rain, sun, grid, blinks, lightning, traffic). Measured 54 ms/frame (~18 fps) on the board. See [ASSETS](ASSETS.md).

## 2026-10-25 — v1.5.0: Scene Studio, scene engine and live tuning

- **Studio as a local web app** (`python -m studio`, `Scene Studio.cmd`) rather than PySide6: easier to make look good, no new dependencies.
- **One engine, two hosts:** the firmware scene engine is built into a Windows DLL for the Studio's previews. Previews match the device, and effects are written only in C++.
- **Tune blobs** (`tune.h`) carry unsaved edits to both the preview and the device (`!TUNE`), so tuning needs no reflash.
- **Profiles own layout:** pages, `scene:<id>` pages, up to 16 playlists, screensaver target and ring colours are compiled from `profiles/*.json` into git-ignored headers.
- **Licensing:** third-party packs stay git-ignored (the repo is public). Only CC0 art is committed (Ansimuz Miami-synth and cyberpunk-street, PixelPatterns). The GPL open_spectre and the unlicensed Video_eq were used for ideas only; termflix and sysc-Go (MIT) ideas are credited per entry.

## 2026-10-25 — v1.6.0 System page and serial-thread fix

- **Fix:** the display stopped updating because a Studio pause cleared the serial handle mid-write and the uncaught `AttributeError` killed the serial thread silently (pythonw has no stderr). The loop now uses a local handle and survives any exception.
- **System page** (`system`): CPU history and per-core bars, memory, disk and network rates, top three processes. Stats travel as a separate 1 Hz `{"t":"sys"}` line so the 4 KB usage push keeps its cadence; the device keeps 60 s of history. Needs `psutil`. No GPU stats (no vendor-neutral source without extra tooling).
- **System page redesign** (same day): owner wanted CPU, RAM, GPU, disk R/W, upload and download only, no graphs, smoother updates. Dropped histories and the process scan (it blocked the serial loop every 3 s, causing stutter). Added GPU load from Windows "GPU Engine" PDH counters via ctypes (busiest engine type, as Task Manager shows). Values ease on the device at ~250 ms.

## 2026-10-25 — v1.7.0 Theme shift replaces per-theme copies

- **Two entries per scene:** the original (its picked theme) and `<id>-shift`, which cross-fades through the ticked themes. All themes are ticked by default (a scene with no `cycle` uses every theme). `variants` is retired. The owner wanted fewer near-duplicate copies and themes they can edit in one place.
- **Studio:** the theme list ticks themes for the shift, a toggle previews the original or the shift, and hold and fade are always editable. Tune blobs carry the cycle only for the shift entry. `MAX_CYCLE` went from 5 to 16 (needs a reflash for live tuning on the device).
- **Fix:** on Windows, `SO_REUSEADDR` let a second Studio bind port 8798 alongside the first, so requests split between old and new code (broken previews, settings that "did nothing"). The server now binds exclusively, so a second launch only opens a window.

## 2026-10-25 — v1.8.0 Long-press home, footer status dot, reliable link status

- **Long-press home:** holding the screen for `UI_HOLD_MS` (700 ms) jumps to `UI_HOME_PAGE` (the AI Usage console), also leaving the screensaver or a `!SHOW` page. It fires while still held, so the release is not counted as a tap. The old "ignore holds over 1.5 s" rule is gone.
- **Footer dot:** the `CONNECTED`/`STALE`/`SOURCE ERROR` word overlapped the age because the footer reserved one dot slot per page (198 px with 19 pages, after the page counter replaced the dots). It is now a green/amber/red dot, and the reservation matches the real page indicator.
- **"Unreliable connection" investigation:** the serial link was healthy (no unplanned closes, no parse errors since the 1.6.0 development flash; payload 0.9 KB against a 4 KB line buffer). The real cause: T3 re-polls Claude quota only every few minutes, and an idle account went 14+ minutes without a reading while Codex refreshed every ~20 s. The footer showed the oldest age and turned amber past 20 minutes. Now the footer shows the newest reading, the dot reflects only the link (no payload for 30 s) and source errors, and the stale threshold is 60 minutes (service and firmware). Per-card `STALE` labels still mark old readings.
- **Renamed accounts:** the owner renamed the T3 instances to `A`/`B`; those names matched no console row and showed `--`. Unmatched names now fill the free Claude rows in service order (T3 cache-file order).

## 2026-10-25 — v1.9.0 SVG images

- **SVG sources:** `asset_convert.py` rasterizes `.svg` with `resvg-py` (prebuilt wheels, no Cairo install on Windows), fitted to 300x210 by the `viewBox`. An optional `bg` flattens anti-aliased edges onto the page colour, because RGB332 has no alpha and a plain 128 cut leaves jagged edges.
- **Images page rotation:** manifest entries with `"image": true` rotate every `UI_IMAGE_SECONDS` (10 s). Each turn restarts its animation. The owner's grid logo (`assets/img/grid_logo_1_light.svg`, 3.5 KB encoded) is the SVG test case; the device capture is in `docs/img/svg-logo.png`.

## 2026-10-25 — v1.10.0 Studio UX pass (Studio only, firmware unchanged at 1.9.0)

- **Review:** all five tabs at 1280 and 900 px. Unsaved-change warnings and flash progress already existed. The gaps were visibility, keyboard access and small labels.
- **Changes:** a more visible "Unsaved changes" chip; ↑/↓ move buttons on enabled pages (keyboard alternative to dragging, focus follows the row); `:focus-visible` outlines and a reduced-motion rule; toasts announced (`aria-live`); thumbnail and switch labels; a theme badge on themed or shift thumbnails; library filter counts; the Display tab captures on arrival; button tooltips that say what Save and Send do; no button text wrapping at narrow widths; Images described as an image rotation.
- **Deferred:** grouping the 19-row page list (main pages vs scene pages) needs a design sketch first. Using one term for display/device across UI and docs is also still open.

## 2026-10-25 — v1.11.0 Profiles, random weather, display wording

- **Profiles:** Default (Console → System → Parallax; Console sleeps to the Companion face; System and Parallax never sleep), Dev (every page and every original scene) and Dev (themes) (theme-shift playlist and every shift scene). They were generated from the library so the scene lists are exact. Details is no longer required; only Console is (the long-press home).
- **Random weather:** playlists take `"weather": "random"`. Each scene turn picks clear, rain, snow or storm (rain plus lightning). The firmware replaces the scene's own weather effects and keeps its stars. The Studio playlist editor has a "Random weather" checkbox.
- **Wording:** the owner calls the hardware "the display"; Studio strings were updated, and the rule is recorded in GOALS.md.

## 2026-10-26 - T-013 compact quota grid

- **Grid layout:** `console_layout: "grid"` in a profile (Studio: Console tab, Console layout Rows/Grid) emits `UI_CONSOLE_LAYOUT 1`. Omitted or "rows" keeps the three-row renderer. Default profile is Grid; others unchanged.
- **Accounts:** the model keeps six accounts (was four). Grid shows service order, 3x2 landscape / 2x3 portrait. Six is the current model cap; the renderer's paging branch is unreachable. Windows carry the service label (5h, 7d, or a daily window); a missing window shows `--`.
- **Gemini source:** the T3 cache for the `antigravity` driver carries `usageLimits` (5-hour and weekly), so the collector now includes it (default name Gemini). No new network access.
- **Production evidence:** default-profile build succeeded (583,279 bytes with local scenes); flashed to the connected display and restarted the existing service without replacing local configuration. Coordinator inspected `build/console-grid.png`: all four live accounts, nested rings, percentages and countdowns fit without overlap. Source review is pending. No tests run (not authorized); portrait, Rows regression and Studio clicks remain deferred.

## 2026-10-26
- Grid ring refinement: owner requested greater 5h detail; Session/5h now uses the larger outer ring and Weekly the inner yellow ring. Rebuilt, flashed and inspected the live four-account framebuffer at build/console-grid.png; no overlap. Tests deferred.
- Source review reconciled: removed unreachable paging code and corrected the six-account limit in docs. Live capture includes 100% beside multi-day reset captions without overlap, resolving the review's calculated text-fit risk for the current windows. Larger account sets and portrait remain follow-up acceptance.
- Wrap-up: v1.12.0 versions the delivered compact grid; handoff and ticket index reconciled, grid ticket renamed T-021 to avoid the existing T-013 profiles allocation. No open PRs. Tests remain deferred; public push awaits owner approval under GOALS.md. Retrospective logged with paid cost UNKNOWN and no lane promotion.

## 2026-10-27 - T-022 correct Antigravity quota and pin five cells

- **Wrong source:** T3's `antigravity` cache entry contains only `3p-5h` / `3p-weekly` (Claude & GPT shared allowance), not Gemini. The collector suppresses that entry when the direct probe is enabled.
- **Direct probe:** read-only `fetchAvailableModels` using T3's stored Antigravity login. `quotaInfo.remainingFraction` is the fraction REMAINING of the 5-hour Gemini window (`used = 1 - remaining`); `weeklyQuotaInfo` is optional and its absence keeps the weekly line `--`. Current observed Gemini remaining 0.928 (about 7% used) versus the misleading 3p cache at 0% used. Five-minute cadence on success and failure, bounded 8 s requests, in-memory access token, last good reading kept with its original check time. No T3/agy writes, new deps, logins, or model calls. Credentials, raw responses and request exceptions never reach logs or the device payload.
- **Argon:** distinct `gemini-4-argon` card. That model is absent from this token's list, so the card is stable but unknown with `no independent quota`; family and 3p numbers are never substituted.
- **Layout:** landscape grid pins A top left, Codex top centre, Antigrav top right, B bottom left, reserved centre bottom (always empty), Argon bottom right. Generic first-six order remains for portrait and unnamed setups. Rows now accepts `A`/`B` and excludes other providers from Claude fallback (fixing A/B resolving to the Gemini row).
- **Docs/threshold:** corrected the stale threshold wording to 60 minutes (service `limits_stale_s` 3600, firmware `CLIENT_STALE_S`).
- **Idle delay:** owner requested twice as long before saving; Default and firmware fallback now use 60 seconds for Console/Details. Generated installed profile confirms 60000 ms for both. Timed transition acceptance remains deferred.
- **Evidence:** final Default production build passed (583,991 bytes flash / 88,608 bytes static RAM), COM6 flash hash verified, service restarted. Live service reports Gemini about 10% used and Argon unavailable. Coordinator inspected `build/t022-console.png`: A/B left, Codex top centre, Antigrav/Argon right, bottom centre blank; unknown weekly/Argon values use `--`. Logs: `build/t022-final-build.log`, `build/t022-final-flash.log`. Retained fixture tests were not executed (sprint-end phase).
- **Review/routing:** DeepSeek free implementation and Beam source review passed; required second review via free-review failed with ECONNREFUSED and is unavailable, not a pass. Coordinator inspected critical logic and excluded Argon from the Gemini aggregate, cleared retained readings on profile changes, and bounded configurable polling/timeouts. Shadow routing capture was omitted (process gap); paid cost UNKNOWN, no savings/promotion claim. No public push or release tag; exact Argon source remains open.

## 2026-10-30 — CPAMC Proxy home view
- Owner switched to CPAMC (CLIProxyAPI, 127.0.0.1:8317); the old Console went to 0% because its T3 caches stopped updating once the direct T3 providers were disabled.
- New Proxy home view (T-027..T-032): one tile per proxy group with quota pooled across accounts, next reset only, danger icon only for actionable problems, System card in a spare slot. The Console stays selectable.
- Decision: live usage comes from CPAMC's `/v0/management/api-call` passthrough (no plugin), mapped by per-provider JSON profiles (`service/aimon/profiles`) so new providers are data, not code.
- xAI reports monthly use but no limit, so it's hidden for now to free a slot (Mistral Vibe candidate).
- Free lanes hit their limits; firmware went to Sonnet and the service was implemented inline for owner priority. Verified by live polls and framebuffer captures; tests deferred to sprint end.

## 2026-11-03 — v1.15.1 patch
- 5h shows 0% left when 7d is exhausted; the rule lives in both payload paths (`snapshot.build_payload` tiles and `cpamc.pool_groups` proxy rings), since Codex renders through the proxy path.
- Antigravity resets use the earliest Gemini model reset. Service-only; firmware unchanged.

## 2026-11-05 — Codex console fix
- Console Codex tile now gets limits from ~/.codex logs via a ChatGPT-plan fallback match (7fc7c6a). API-key proxy accounts remain "unsupported" by design. Tests deferred.

## 2026-11-05 — Antigrav cooldown and weekly source
- The tile's cooldown was the soonest 0% window of any pool, from the cross-account average, so it disagreed with the 24HR BURN PILE. It is now Flash's soonest per-account 7d cooldown, countdown only; the Cl/GPT pool is labelled Claude; Argon's next reset sits in its 5h slot.
- The direct Antigrav probe also reads `retrieveUserQuotaSummary` (agy `/usage`). T3's login is a different account from the CPAMC ones, so the console cards remain 5h-only; the Proxy view has the real numbers.
- Verified: live CPAMC buckets vs agy `/usage`, framebuffer captures, 54 service tests. Firmware-only commits ran no tests.

## 2026-11-09 — Harden pass
- Service suite ran in an owner-declared phase: 58 tests OK. Secret and unsafe-call scans clean. Firmware not rebuilt.
- Owner's "Argon shows a reset time, Flash and Claude don't" is by design: the countdown draws only for a weekly window at 0% left with a reset time. Report: `docs/release/HARDEN_2026-11-09.md`.
- Open: O5 (0.41% rounds to 0% and counts as a cooldown).

## 2026-11-11 — CPAMC moved to Tailscale
- CPAMC (CLIProxyAPI) now binds to the owner's Tailscale address instead of loopback. The proxy source takes its base URL from `CPAMC_URL` (environment or the gitignored `service/.cpamc.env`), defaulting to `http://127.0.0.1:8317`, so no private address is tracked.
- The management key had been rotated that day; the stored key returned 401 until replaced. Traffic is plain HTTP inside the WireGuard tunnel; the proxy must stay bound to the Tailscale interface, not a public one.
- Verified by a live management call (12 accounts) and 5 s polling in `logs/aimon.log` after a service restart. Tests deferred; firmware untouched.

## 2026-11-26 ? Retire Argon pool and card
- Antigravity no longer provides dedicated Argon quota; retired Argon across `AIUsageMonitor` (`06354ad`, service-only, no firmware flash), `model-router` (`7551d8e`), `~/.agents` hooks (`296a79e`), and `models.md` (`0ccd411`).
- Proxy Antigrav tile now renders two pools (`Neon` and `Claude`); direct Antigravity source emits only `Antigrav` while still excluding legacy `gemini-4-argon` entries from `_gemini_windows`.
- Verified live on device via `build/check-proxy.png` and `build/check-console.png` after restarting `aimon`; `model-router` (90/90) and `~/.agents/tools` (57/57) test suites pass.
