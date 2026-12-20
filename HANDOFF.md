# Proxy reset countdowns (2026-12-19)

- The owner missed resets because the tile countdowns and the burn pile showed a later reset than the real one. Cause: accounts whose percentage was cached were left out of `z` and out of the burn pile. The soonest-resetting account was often the cached one, for example a Claude account over its limit whose header utilization was above 1.0, which was rejected as an invalid reading.
- Fixed: `z` now uses every account's future deadline. The burn pile lists cached accounts in muted color. Over-limit Claude readings count as 0% left and stay current. Failed and incomplete quota probes are logged (`cpamc.probe_status`, `cpamc.probe_incomplete`). This reverses the Dec 4 choice to exclude cached readings from reset notices.
- Early resets: a rejected Claude account is now rechecked every 15 minutes until its reported reset. A recheck that shows quota again clears the limit (`cpamc.limit_lifted_early` in the log), so a spent banked reset or a provider-wide reset shows within 15 minutes.
- Account numbers follow CPAMC's auth index order, which is stable while the same accounts stay signed in.
- Current state: `main` at `fc1590d` (service) on top of `19c578e` (service and firmware), pushed. Firmware 1.16.0 built from `profiles/my.json` and flashed to COM6; the scheduled service runs the new code.
- Validation: 54 focused service tests pass (`test_cpamc_freshness`, `test_cpamc_callback_bridge`, the Proxy classes in `test_service`). New regressions fail on the previous code. Live: every tile countdown matched the provider resets to the minute; a fed frame with a cached Claude account kept its burn pile row, drawn muted.
- Remaining: the early-clear path has only been exercised by tests. The next time a Claude account is rejected, check `logs/aimon.log` for `cpamc.limit_lifted_early` after a banked reset, and that the tile countdown follows. No blocker.

# Claude Proxy quota recovery (2026-12-04)

- The scheduled service and the ESP32 were updated from `my-setup`. This morning the USB link and Codex quota were current while the Claude group held readings almost 24 hours old. Anthropic returned HTTP 429, and CPAMC reported an invalid refresh token for one account during diagnosis.
- Current accounts now supply each displayed percentage and reset time when available. The display keeps cached readings muted and excludes them from reset notices. Health retains the stale warning until enabled accounts report current quota.
- After deployment, CPAMC listed three enabled Claude accounts and one disabled account. At the first scheduled five-minute refresh, all three enabled Claude accounts reported current quota (67% short and 3% weekly), with a fresh COM6 acknowledgment and no pending quota backoff. The focused replay covered HTTP 401 and 429, unaffected-account updates, retained cache, and automatic recovery. Four focused checks passed. Built and flashed with hash verification.
- Overnight behavior on the new build remains unobserved. On the next overnight check, inspect `/healthz` for Claude `c`, `qc`, `age` and `proxy_quota_rate_limits` before restarting anything. A disabled account only needs attention if it is meant to contribute again. No changes to CPAMC accounts were made by this patch.

# USB recovery and Claude Proxy quota (2026-12-02)

- Current deployment is the scheduled aimon service on this PC from `my-setup`, with implementation through `1ba5e01`. The ESP32 on COM6 still runs firmware 1.16.0. Antigravity quota calls remain off.
- USB now retries after failed opens and writes without moving the deadline while waiting (`5ff1562`). The Windows error that caused the initial disconnect was not identified.
- Claude polls honor `Retry-After` and defer through the confirmed Anthropic reset (`d443dd1`, `7c78ddb`). Complete Anthropic quota headers can supply current readings for accounts still under a confirmed limit (`1ba5e01`). The service keeps polling unaffected accounts. Anonymous retry deadlines appear in `/healthz` (`6720a6e`).
- Focused checks covered the serial retry loop, quota freshness, and deadline handling. Live health and the [display capture](build/claude-current-quota.png) confirmed four Claude accounts, a green quota indicator, and fresh COM6 acknowledgments. The capture is an ignored local artifact. The full suite was not run.
- At wrapup, two Claude accounts remained under confirmed limits. The next probe was scheduled for 10:20 p.m. Toronto time. To verify the actual rollover, check `/healthz` after that time for the deferred account count and quota freshness. The scheduled retry is automatic.
- New-ref pushes now check the commits introduced to the destination (`dc91eca`). The first push of `my-setup` passed both hooks. The full-history audit still rejects the inherited attribution issue. No open PRs at wrapup. Service and hook changes only, with no firmware flash or release tag.

# Antigravity quota calls off by default (2026-12-01)

- Owner decision: no Google calls with agy's login, to avoid another account suspension. `antigravity_enabled` now defaults to `false` (`service/aimon/config.py`, example config) and also gates the Proxy home's `"direct": "t3"` group (`CpamcSource(direct_enabled=...)` in `cpamc.py`, wired in `server.py`). CPAMC Antigravity auth files stay stripped, so nothing reaches Google by either route. Antigrav no longer appears on either page; opting back in is `"antigravity_enabled": true` in `service/aimon.config.json`.
- New test `test_default_makes_no_google_calls_even_with_a_valid_login`; fixed the 3 stale `T3LimitsTests` fixtures (orphaned-cache filter from `f16e5bb`).
- Follow-up (`dbbc643`): T3's `antigravity` cache entry is always suppressed in `snapshot.py`, so no empty Agy tile on the Console. Test `test_antigravity_cache_tile_hidden_when_probe_off`.
- Validation: full suite 113/113; `aimon` restarted 22:19, log shows no `antigravity.probe` after restart, `/healthz` and `/v1/status` have no Antigrav (Console accounts: Claude). Service-only; no firmware flash or tag.
- Remaining: none. Revisit only if the owner wants Gemini quota back (`"antigravity_enabled": true` in `service/aimon.config.json`) or the suspended account's appeal resolves.

# Active T3 Antigravity instance tracking (2026-11-29)

- Cause: switching to a newly configured `antigravity` instance in T3 stopped showing on the display because `agy 1.5.20` writes `antigravity-oauth-token` (without client credentials) under `sha256(instanceId)`, while `service/aimon/sources/antigravity.py` only looked for legacy `acp_token.json` and fell back to the sole legacy profile left inside the disabled first instance's folder.
- Fix (`ab6b906`, `service/aimon/sources/antigravity.py`, `service/aimon/sources/cpamc.py`): Antigravity remains direct via T3 Code's active `agy` login (never CPAMC; `profiles/antigravity.json` sets `"direct": "t3"` and `cpamc.py` strips CPAMC Antigravity auth files). When `settings.json` defines `antigravity` instances, `discover_token` resolves only enabled instances (`sha256(instanceId)`), never falls back to a disabled instance, prefers `antigravity-oauth-token` (`token.access_token` + `token.expiry`), and aligns `USER_AGENT` (`antigravity/hub/2.34.0 windows/amd64`) so Console also receives 7d alongside 5h. `agy`-managed tokens are never OAuth-refreshed by Python: once expired they retain last-good readings as stale and immediately re-probe when `agy` refreshes the token file on disk. When all Antigravity instances are disabled in T3, Antigrav is omitted cleanly from both Proxy and Console views; flipping the enabled instance switches on the next poll (~5 s Proxy / ~2 s Console).
- Owner decision: keep one Antigravity provider active at a time in T3 and switch manually when quota is used up.
- Verification & wrap-up status: 32/32 targeted Antigravity + Proxy freshness tests and 108/111 full suite passed (`python -m unittest discover -s service/tests -v`; 3 pre-existing `T3LimitsTests` fixture errors from `f16e5bb` untouched), live `AI Usage Monitor (aimon)` restarted, `/healthz` (`Antigrav` Neon 5h 65% / 7d 80% remaining, Claude 100%) and `/v1/status` (Console 5h + 7d) verified, and `build/check-active-antigrav.png` inspected. Clean working tree on `main`, no open PRs, `doctor.py --quick --session-start` clean, 0 unrecorded delegates. Service-only change; no firmware build/flash or release tag.

# AI Usage Monitor startup ownership (2026-11-29)

- The tray, logon trigger, and five-minute watchdog now share the existing `AI Usage Monitor (aimon)` task. Start re-enables it, Stop disables it until Start, and Restart replaces its monitor process. Direct launch remains available without an installed task. Implementation commit `00a7e46`.
- The standalone process was moved under Task Scheduler on this PC. Live checks passed for Start, Stop, Restart, HTTP 200 on `/healthz`, and a fresh ESP32 acknowledgment on `COM6`. The 01:00 watchdog attempt kept the same listener and produced no bind error. Windows recorded the skipped attempt as `0x800710E0` under `IgnoreNew`.
- For runtime checks, use `scripts/service.ps1 status` and confirm a single listener on port 8797 and a recent serial acknowledgment. The direct-launch path was checked with mocked Windows calls. No firmware build or flash was needed for this launcher change.
- No remaining action or blocker for the startup fix. Service-only patch, with no version tag or GitHub release per project policy.

# Second Antigravity account suspended by Google (2026-11-27)

- Finding: the second CPAMC `antigravity` auth file gets `403 PERMISSION_DENIED` / `TOS_VIOLATION` from Google on every request (first logged 2026-11-26 11:52). Its quota endpoint still reads 100%, so the display looked healthy. The 2026-11-26 re-enable below only masked this.
- Done: disabled that auth file in CPAMC (`PATCH /v0/management/auth-files/status`, `disabled: true`). `cpa_reset_priority.py` skips disabled files, so it stays off. Display now shows Antigrav x1.
- Do not re-enable it unless the owner says Google's appeal succeeded. The appeal is the owner's account action (submitted 2026-11-27).
- Then (owner): Antigravity never goes through CPAMC. Disabled the first Antigravity auth file in CPAMC too. The Antigrav Proxy group now reads T3's stored Antigravity login directly (`"direct": "t3"` in `profiles/antigravity.json`, `CpamcSource._direct_accounts`/`_api_call`). Service restarted; capture `build/check-antigrav-direct.png` shows `Antigrav x1` (Neon 7d 0%, resets ~12-03; Claude pool 7d 50%). Tests not run (repo rule).
- Outside this repo: T3 P-Gemini (`codex_proxy_gemini`) disabled on this PC and magi; Neon lanes route to `antigravity/gemini-4-neon` (model-router `0c6888e`, rules `ae0080a`, fleet `51e30cf`). T3 direct Antigravity works (verified 2026-11-27: signed in as the second account, task reached the model and got "Individual quota reached", resets ~12-03). Login recipe for a T3 Antigravity home: in a fresh PowerShell set `AGY_ACP_FORCE_FILE_STORAGE=1` and `SSH_CONNECTION="127.0.0.1 0 127.0.0.1 22"`, then `agy acp --login --gemini-dir <T3 provider home> --app-data-dir antigravity-acp` and paste the code. `GEMINI_HOME` is ignored by the login; without the SSH variable the token goes to Windows Credential Manager, which T3's agy (file storage) never reads. T3 then stays "unauthenticated" until the provider instance is toggled off/on in settings (it only flips to authenticated when a session starts). Each Antigravity account needs its own T3 provider instance and home; add a second only if the appeal succeeds.
- Recipe synced to the shared rule (`~/.agents/rules/quota-saturation.md`, Home `54d2243`) and pulled on magi (fleet check 0 changes, 0 errors; FLEET.md updated). The aimon direct reader now uses the same home's token, which is the second account.
- Decided (owner, O13): keep one personal Antigravity account in T3 (the second account). No Gemini API key for now, no second T3 Antigravity instance, no switching accounts on quota exhaustion; background was the owner's risk notes (account switching on one machine has drawn automated false-positive bans). The suspended account's appeal is still pending; nothing to do until the owner reports its outcome. Release/tag: none (service change ships as a patch per O8).

# Catchup: callback bridge watchdog & Windows single-instance bind (2026-11-27)

- Objective: complete `/catchup` inventory and resolve automatable gaps without touching owner-only or blocked items.
- Done (service/script-only, no firmware flash):
  - Added a 5-minute repeating watchdog trigger (`IgnoreNew`, matching `scripts/service.ps1`) to `scripts/cpamc-callback-bridge.ps1` and re-installed the **CPAMC Callback Bridge** scheduled task (which had stayed down since the 2026-11-22 outside kill, breaking local `127.0.0.1:8317` Claude OAuth callbacks).
  - Disabled `allow_reuse_address` on Windows (`sys.platform != "win32"`, matching `studio/server.py`) in `service/aimon/server.py` (`_AimonHTTPServer`) and `scripts/cpamc_callback_bridge.py` (`_BridgeHTTPServer`) so watchdog/manual launches cannot bind duplicate listeners on ports `8797` or `8317`.
  - Restarted `AI Usage Monitor (aimon)` cleanly via its scheduled task (clearing the duplicate `pythonw -m aimon` process) and cleaned up stale `Argon` wording in `O9` in `tasks/todo.md`; logged changes in `docs/MY_CHANGES.md`.
- Validation: verified both `127.0.0.1:8797` and `127.0.0.1:8317` reject duplicate binds (`WSAEADDRINUSE 10048`), single listener per port, `/_bridge/health` OK, `/healthz` OK with `COM6` connected and `Claude c=4`, `Codex c=2`, `Antigrav c=2`, `attn=0`. Test suites deferred per repo/testing rules (`ProxyAddressTests`, `ProxyCooldownTests`, `ProxyResetCreditTests` remain unrun).
- Remaining: no open auto or owner items (`O4` and `O9` closed 2026-11-27; Console Antigrav stays as is). Only blocked items (`B1`, `B2`, `B6`) remain in `tasks/todo.md`. No open GitHub issues, no extra worktrees/branches.

# Filter T3 proxies off Console & restore Antigrav x2 (2026-11-26)

- Objective: restore the second Antigravity account on the Proxy page and stop T3 proxy/orphaned caches (`P-Claude`, `P-Codex`, `P-Gemini`, `ChatGPT - Cx A`) from appearing as dashed `--` tiles on the Console page.
- Done (`main` `f16e5bb`, pushed; service-only, no firmware flash):
  - Re-enabled the disabled second `antigravity` auth file in CPAMC (`PATCH /v0/management/auth-files/status`), restoring `Antigrav x2` (`PROXY (8)`).
  - Updated `service/aimon/sources/t3_limits.py` to read `providerInstances` from `~/.t3/userdata/settings.json` and skip proxy instances (`*_BASE_URL` env overrides), disabled instances, and orphaned cache files not present in `settings.json`; logged in `docs/MY_CHANGES.md`.
  - Restarted `aimon` (clearing a duplicate `pythonw -m aimon` process) and rebooted the ESP32 over serial to clear cached stale proxy tiles from RAM.
  - Diagnosed `Claude STALE` / warning triangle to the owner's cancelled 4th Claude account (`unauthorized (refresh token invalid)` + `429` on `/api/oauth/usage`); confirmed `cpamc.py` hides disabled accounts automatically within ~5 s.
- Validation: live `/v1/device` and `/v1/status` plus captured display frames (`build/verify-proxy.png` shows `PROXY (8)` / `Antigrav x2`; `build/verify-console.png` shows `AI USAGE (2)` with only `Claude` and `Antigrav`). No open PRs; no release/tag (service-only fix).
- Remaining: none from this session. Older open items (O4, O9, B1, B2, B6) stay in `tasks/todo.md`.

# Retire Argon across AIUsageMonitor and model-router (2026-11-26)

- Objective: Antigravity no longer has dedicated Argon quota; retire Argon across `AIUsageMonitor`, `model-router`, shared hooks, and `models.md` in favor of Neon and the orchestrator.
- Plan & review: drafted plan and had Sol 6.2 (`gpt-6.2-sol`, low) review it (4 Important, 1 Nit ? all incorporated before implementation).
- Done (`AIUsageMonitor` `main` `06354ad`, pushed; service-only, no firmware flash):
  - Removed the `argon` window, tile pool, and cooldown mapping from `service/aimon/profiles/antigravity.json` (Antigrav tile now shows `Neon` and `Claude`; `drawProxyMulti` sizes 2 pools dynamically; `cpa_reset_priority.py` ranks by `3p`).
  - Stopped emitting `antigravity_argon` in `service/aimon/sources/antigravity.py` and `service/aimon/snapshot.py` while keeping the `ARGON_MODEL` filter inside `_gemini_windows` so legacy responses cannot skew Gemini quota.
  - Updated `service/tests/test_service.py` and `docs/DATA_SOURCES.md`.
- Done outside this repo (all committed and pushed):
  - `model-router` (`7551d8e`): removed Argon from `scout`/`tiny` (`Haiku 5.5 -> Terra 6.1 -> Sonnet 5.5`), held Argon across all tasks in `task-trust.json`, removed `agy-argon` from `pool-status.json`, added `scout`/`tiny` rejection tests, updated `SKILL.md`, `probation.md`, `TRUST-ROUTING.md`.
  - `~/.agents` (`296a79e`): `pool-status-update.py` returns `None` for retired `gemini-4-argon*` before provider fallback; `delegate-nudge.py` replaced `"argon"` with `"neon"` in `ORCH_KEYS`; updated `test_pool_status_update.py`.
  - `Global-Project-Management` (`0ccd411`): removed Argon from `system/instructions-v2/shared/models.md` and logged the 2026-11-26 retirement.
- Validation: `AIUsageMonitor` service restarted and both live display pages verified (`build/check-proxy.png` shows 2-ring Antigrav tile `Neon`/`Claude`; `build/check-console.png` shows `Antigrav` present and `Argon` absent). `model-router` 90/90 tests OK, `~/.agents/tools/tests` 57/57 OK, `doctor.py` 16/17 OK (1 pre-existing stale passed-reset check in `pool-status.json`). No open PRs; no release/tag (service-only change).
- Remaining: none from this session. Older open items (O4, O9, B1, B2, B6) stay in `tasks/todo.md`.

# Service watchdog and branch consolidation (2026-11-23)

- Objective: find why the monitor stopped updating, fix it, prevent a repeat.
- Cause: on 2026-11-22 at 18:58 an UnderAssault subagent ran
  `Get-Process python* | Stop-Process -Force`, which also killed `pythonw -m aimon`.
  The logon task's RestartCount does not cover outside kills, so it stayed down.
- Fixes: `scripts/service.ps1 install` adds a 5-minute repeating trigger with
  IgnoreNew (re-registered on this PC). Shared rule "stop only processes you
  started, by PID" in `~/.agents/rules/testing-git-security.md` (5737f04), synced
  to magi and verified in a fresh magi session (FLEET.md 5f162f2).
- Validation: a forced kill by PID recovered after 298 s with serial reconnected;
  the service has run since; screenshot shows live data. No suites run.
- Branch: my-setup merged into main (3ebf240) and deleted locally and on origin.
  No open PRs. No release or tag (service-script patch, per O8 policy).
- Remaining: nothing new. Older open items (O4, O9, B1, B2, B6) stay in tasks/todo.md.

# Supported Neon proxy setup (2026-11-22)

- Wrapup: installed service/USB/callback bridge health verified; shared-instance
  sync reports In sync. No open PRs to merge. Completed my-setup branch published
  with public privacy and attribution guards passing. (Superseded 2026-11-23:
  my-setup merged into main and deleted; only main remains.) Private router and shared-policy
  commits also pushed. Existing validation is reused for unchanged code.
- Standing use policy is now enforced in model-router commit532c6c3: both eligible
  implementation and mechanical lanes choose Neon medium with pilot/scope flags,
  even when usage meters are unknown. Forty-nine targeted routing/trust checks
  passed. Real exhaustion, exclusions and independent review remain enforced.
- Remaining limits: real provider OAuth sign-in untested; sustained Neon reliability
  awaits ordinary work; fifth organic-output review still pending. Session spend
  is UNKNOWN: exact-session token lookup did not match; no savings claim. Historical
  backlog stays in tasks/todo.md; unrelated shared-root work is preserved.

- Fixed and verified real tool-agent use. P-Gemini now has its own Codex home,
  Gemini default and documented model_instructions_file override with neutral
  opening persona; existing endpoint/auth and remaining operating/safety rules
  preserved. Other proxy provider configuration unchanged. Shared skills linked.
- A cached pre-change provider process initially kept sending old instructions;
  stopped only that idle P-Gemini process, then a fresh task completed normally.
  Neon read a ticket, created scripts/check_neon_setup.py via apply_patch and
  ran it with exit0. Parent Sol reviewed file and actual activity, verified positive
  and missing-home exit0/exit1 behavior, and clarified the structural-rule flag.
- One accepted organic mechanical output, not a model promotion or a claim of
  long-term reliability. Pilot/availability records updated; no quota/billing or
  login change, no new model-request proxy or rewrites. The checker is local
  structural validation only. Setup references and caveats: docs/CPAMC_LOGIN.md.
- Owner correction: consult supported integration docs before exhaustive request
  bisection. Preserve the learned lesson; no more synthetic sweeps needed.
- Earlier display/callback fixes remain installed. Work stays on my-setup; no
  release/tag or additional device changes in this configuration task.

# Claude resets, ETA and CPAMC callbacks (2026-11-22) - HISTORY

- Installed Claude reset inventory via read-only cedar_ember=1 usage query,
  existing anonymous rc/rx transport and Messages expiry reminder. All four live
  accounts currently report no grants; unknown is not zero. Short nonexpired5h
  grid ETA turns white at<=30m. Near-expiry credits sort first and remain visible
  under overflow. Main service and firmware rebuilt/flashed; live data restored.
- Validation:11 parser,18 freshness/integration,2 prior credit checks passed;
  hardware30m/31m/unknown/expired frames inspected under build/reset-eta-*.png.
  Sonnet parser reviewed/refined by parent Sol; independent UI review no blockers.
- CPAMC official8.1.1 installed by existing verified updater; management1.28.3
  unchanged/current. Tiny Neon medium chat works but full agent requests still
  fail upstream RESOURCE_EXHAUSTED429 before patches, before and after update.
  Two bounded tasks failed, no model code or quality pass; receipts recorded.
- Owner clarified callback was Claude or Codex. Final management forwarding
  target is hardcoded loopback despite Tailscale-only API binding. Installed
  CPAMC Callback Bridge limited-user headless logon task, accepting only the two
  final callback GET paths on loopback8317; no management/API forwarding or code
  storage. Eleven offline bridge tests passed; live local health/listeners
  verified. Real provider login was not attempted. Remote-device browsers still
  need callback-URL input; see docs/CPAMC_LOGIN.md.
- Work remains on my-setup; no public push/release or credential changes. Earlier
  quota freshness fix and prior backlog remain below. The next useful Neon check
  needs new evidence, not another identical quota/fullness-based retry.

# Quota freshness warning (2026-11-22) - HISTORY

- Completed on `my-setup`: Proxy quota now has independent observation ages and
  immediate failed-refresh/overdue warnings. Retained numbers stay readable;
  successful account-list polls and USB ACKs cannot make them fresh. Health/status
  expose the same safe proxy state. See docs/PROTOCOL.md and tasks/todo.md.
- Installed service and firmware; personal profile preserves the existing layout.
  Last-good measurements survive failures including authentication/parser errors;
  successful quota probes clear warnings. Optional-plan windows are explicit;
  Antigravity uses the daily quota authority without a mismatching fallback.
- Validation: 16 freshness + 13 existing Proxy tests; firmware build/verified flash;
  landscape/portrait STALE and recovery/live frame inspection. Original repro
  now warns. Evidence remains under ignored build/quota-*.
- Neon pilot was attempted as requested but failed with HTTP 429 before any code.
  No quality verdict. Coordinator implemented; independent reviews found and
  resolved optional-plan and parser-isolation issues. Failure and review receipts
  recorded. Actual serving effort/token costs UNKNOWN. No promotion inferred.
- No public push, tag or release. Prior backlog remains below and in tasks/todo.md.
  Main is untouched; this task followed the supplied personal-branch instructions.

# Contributor attribution cleanup (2026-11-21) - HISTORY

- Objective complete: removed 124 AI co-author trailers from main and added
  commit-message/push guards plus a full-history CI attribution audit.
- Accepted decision: owner explicitly approved replacing published main using
  an exact force-with-lease. Legitimate human identities, credit and dates
  were preserved.
- Tags follow-up (owner approved): all 27 release tags moved to their cleaned
  twins (only 1-2 lines of path redaction differ). AI trailers were dropped from
  two tag messages. The 18 published tags were force-pushed with exact leases;
  v1.2.0-v1.4.2 were unpublished before and have since been pushed. Annotated tags now carry
  the retag date. Old tags are backed up in the ignored
  `build/tags-before-retag.bundle`; GitHub releases remain attached.
- Published state before this documentation wrap-up: `2ffac7a` on main.
  The original refs are backed up in the ignored
  `build/attribution-before.bundle`.
- Repo state: the owner's checkout has only `main` (the owner is upstream, so
  the `my-setup` flow in AGENTS.md/docs is for end users, not this checkout).
  The my-setup and attribution-* branches were deleted after their work was
  confirmed on main. All 27 tags are published and match local.
- Validation: 210 main commits pass the attribution audit; both push guards and
  GitHub attribution CI passed. GitHub's contributor API lists only zdhoward.
  Commit-msg fixtures rejected AI and accepted human credit. Push-handler
  fixtures verified dirty-history rejection, clean-history acceptance, retained
  hook stdin and failure propagation. Doctor passed. No app suites, firmware
  build or flash were needed; app behavior is unchanged.
- Privacy: publication guard exposed historical machine paths. Those were
  redacted in setup notes and the task description; the current code diff was
  limited to that description. The unchanged privacy guard then passed.
- Continuation: edit on main in the owner's checkout. Other clones must resync
  to rewritten main and re-fetch tags (`git fetch --tags --force`) before
  contributing; install attribution hooks after cloning. The pre-rewrite
  history exists only in the ignored build/*.bundle backups and must not be
  merged back.
  Historical short commit IDs below may refer to the backed-up history.
- No open PRs or pending approval for this task. Prior backlog remains in
  tasks/todo.md (O4/O9 and blocked B1/B2/B6); it was not reopened by this task.
- Retro: check full-source privacy before preparing a rewrite; use Git's bundled
  shell when sh is absent from PATH. Recipe updated, shell fallback verified.
  No delegation, lane promotion or measured cost saving claimed.

# Previous: Antigravity endpoint, Neon pool, live-quota rotation (2026-11-21)
- Objective: owner reported auth not rotating and Antigravity monitoring breaking; wants Neon usage visible.
- Done (`bc64d18`, pushed): Antigravity profile reads `daily-cloudcode-pa` first (CPAMC serves its traffic there; the primary endpoint reports a different quota and lacks Neon). First multi-tile pool relabelled **Neon** = shared Gemini Models bucket (Neon, Hydrogen, 3.8 Flash; Neon has no own quota). Neon/Hydrogen/3.8 Flash quota cooldowns mark that pool spent. Profile window field `missing` (Antigravity: 0) so a spent bucket reads 0% not `--`. `cpamc.window_missing` warns once per change when a profile bucket disappears.
- Done outside this repo (`~/.agents` `4b7a272`, pushed): `tools/cpa_reset_priority.py` ranks from live CPAMC quota via this repo's profiles and reader (`service/aimon/sources/cpamc.py`; keep `CpamcSource._live_one`, `read_windows`, `apply_cooldowns` signatures stable or update that tool). Antigravity ranks by Claude/GPT (`3p`) weekly (owner choice); any 0% window or quota cooldown ranks last. Task `CPA-Reset-Priority` now hourly.
- Validation: dry run and the 07:05 hourly run: all 8 accounts `src=live`, order unchanged (already correct). Service restarted; capture `build/neon-check.png` shows Neon 100/100, Claude 7d 75%, Argon 100%. No firmware change (1.16.0). Tests not run (deferred).
- Open: none from this session. Still open from earlier: O4 (third Claude account 7d 0%, check `/usage`), O9 (Console Antigrav/Argon cards read T3's other Google login).

# Catchup (2026-11-13)
- Done: removed all 29 stale `t3/*` worktrees and local branches (28 merged into `main`; the superseded draft `t3/optional-pages-screensaver` was later deleted from `origin` too). The backup folders (worktree bundle, and the 2026-10-25 art backup after every art file was confirmed present in `assets/`) were deleted on the owner's say-so. Only `main` remains, locally and on `origin`.
- Done: confirmed GPM's CPAMC priorities (read-only): every active account is ranked. Added `ProxyAddressTests` for `load_base` (not run, deferred). Haiku followed `add-card.md` to a green build (not flashed); its gaps are fixed in `add-card.md` and `customise-safely.md`.
- Stale notes dropped: the HEALTH hook already probes the Tailscale address; P-Gemini is working.
- Owner answers (recorded in GOALS.md "Owner answers"): keep the account count, no next provider (T-033 closed), patch fixes ship on `main` with no tag (minor versions get a tag and release), Flash/Claude cooldowns unchanged.
- Done after the answers: any quota left shows at least 1% (`cpamc._pct`, `ProxyPercentTests` not run; service restarted). README trimmed. Gemini Flash dry-ran the README setup prompt on a clean clone to a green build (no flash); its 7 gaps are fixed in README, SETUP.md (new "Proxy view" section for `.cpamc.env`), customise-safely.md and `doctor.ps1` (now checks Python packages).
- Open for the owner: O4, check the third Claude account on the display (reads 7d 0%) in `/usage`; O9, the Console Antigrav/Argon cards still read T3's other Google login (Proxy home is correct). Blocked: B1 (next minor release), B2 (hardware), B6 (backlog). Firmware untouched (1.16.0).

# Wrap-up (2026-11-12, CPAMC moved to Tailscale)
- Done: CPAMC now runs on this PC bound to the owner's Tailscale IP (not 127.0.0.1). The service reads its address from `CPAMC_URL` (env var or the gitignored `service/.cpamc.env`; default stays `http://127.0.0.1:8317`) via `cpamc.load_base()` / `_setting()`. Docs: one line in `docs/CPAMC_HOME.md`. The real address is in no tracked file.
- Validation: management API returns 12 auth entries over the Tailscale address; after `scripts/service.ps1 restart` the log shows `cpamc.poll accounts=12` every 5 s, no source errors, ESP32 acking on COM6. No tests run (deferred); no firmware change (1.16.0).
- Cause of the 401: the proxy's management key hash changed on 2026-11-11 (restart 5:36 PM), so the old key was stale. A first key supplied was a proxy API key (works on `/v1/models`, not management); the second was the management key. `CPAMC_MANAGEMENT_KEY` in `.cpamc.env` is updated. `management-key.txt` in the CPAMC folder is stale: do not trust it.
- Commit status: code and doc edits are committed and pushed by this wrap-up (diff scanned: no IP, key or personal data).
- Open: the session-start HEALTH hook still probes `127.0.0.1:8317` and will report FAIL (hook config is outside this repo; point it at `CPAMC_URL`). Optional: a unit test for `load_base` (env var beats file beats default). Earlier open item from 2026-11-10 still stands: confirm GPM's priority changes.
- Next: owner decides whether to cut a patch release (service-only change; firmware unchanged).

# Wrap-up (2026-11-10, CPAMC priorities check)
- Done: read-only check of Codex routing in CPAMC. Order is correct: soonest-resetting Plus account has the highest priority (20), the later-resetting one is the fallback (10). No repo or CPAMC changes from this thread.
- Finding: Antigravity and xAI accounts have no priority set; Claude order looked stale (two accounts cooling down). Owner wants every active account ranked so fallbacks are ordered too.
- Decision: priorities are owned by the GPM reset-priority job, not this repo. Sent GPM thread 389a2047-6d78-4c2c-ba0e-74a6e9d2b36a the gaps and asked it to cover all providers, rank cooldown accounts, and apply the pending Claude changes. It was still working (building a script) at wrap-up.
- Open: confirm what GPM changed (re-read live priorities, all active accounts should have one). Next scheduled apply was 06:00 on 2026-11-11.
- No open PRs; no firmware or service changes.

# Wrap-up (2026-11-10) — CURRENT
- Done: P-Gemini verified working (CPAMC log shows `gemini-3.8-flash-high` on the first Antigravity account). Display Flash 100% is faithful: Google's quota endpoints report Flash 100% on both accounts despite use. Argon read 100% while both accounts hold 429 quota cooldowns (really 0%): fixed with `cpamc.apply_cooldowns` + `cooldown_pools` in `service/aimon/profiles/antigravity.json`. Service restarted, capture `build/argon-cooldown.png` shows Argon 7d 0%. Commit `87825da` on main (pushed). Firmware untouched (1.16.0).
- Tests: `ProxyCooldownTests` and `ProxyResetCreditTests` written, not run (deferred to testing phase).
- Open: Flash/Google quota may be unreliable for newer models; optional: add Flash models to `cooldown_pools`, or show per-account request counts. Owner list unchanged (10 items in `tasks/todo.md`, incl. stale `t3/*` worktrees).
- No open PRs; tree clean after wrap-up commit.

# Catchup (2026-11-07)
- Done: T-033.1 (Antigrav `7d` line no longer clipped) and T-033.3 (weekly-only pool draws only the inner ring) in `ui.cpp`; built, flashed to COM6, capture `build/t033-fix.png` inspected. Added `ProxyResetCreditTests` (`rc`); the `tz` test already existed. Tests not run (deferred). Firmware version not bumped.
- Done: T-033.1 and T-033.3 in `ui.cpp` (flashed, capture `build/t033-fix.png`); `rc` tests added. Re-swept 2026-11-10: nothing new to automate. Ledger in `tasks/todo.md`: 0 auto, 10 owner (adds O10: stale `t3/*` worktrees), 6 blocked.

# Handoff — safe-update flow, agent guide, Studio Updates tab (2026-11-06) — CURRENT
- Done: `AGENTS.md` + `docs/recipes/*` + `scripts/doctor.ps1` for agent-guided customising and updates; users work on a `my-setup` branch with `profiles/my.json`, `main` mirrors upstream. Studio **Updates** tab backed by `studio/updater.py` (check, trial-merge preview, backup tag, abort on conflict with an agent prompt, flash/restart, undo). Fixed a stale-backup-tag bug and added the missing `tz` test. Docs updated (README, SETUP, STUDIO, CONTRIBUTING, TEST_REPORT, PROJECT_LOG). Released as **v1.17.0** (tag + GitHub release, notes in docs/RELEASE_1.17.0.md). Firmware is unchanged and still reports 1.16.0 (`FW_VERSION` deliberately not bumped, nothing was reflashed).
- Validation: service 56 OK, Studio 29 OK, third-party check PASS (run this session). UI checked visually for the Updates tab only in its idle state.
- Open: (1) update-available and conflict panels untested through the UI against a real newer upstream. (2) Run the README setup prompt once on a clean checkout (reflashes). (3) Resize recipe unverified on any non-320x240 board. (4) Have a small model follow `add-card.md` to find gaps. (5) Studio must be restarted to load new code after an update. (6) Once a v1.17.1+ exists, use it to exercise the update-available panel for real.

# Previous: v1.16.0 release and README rewrite (2026-11-06)
- Done: Messages card redesign (large rows, colour headings, even spacing, percent drops when the name would be cut). Proxy header shows local date/time from `ts` + new `tz` (service sends `time.localtime().tm_gmtoff`). Released **v1.16.0** (tag + GitHub release, firmware 1.16.0 flashed to COM6, service restarted). Docs updated: README, PROTOCOL (`tz`), UI, `RELEASE_1.16.0.md`, PROJECT_LOG; `docs/img/display-proxy.png` replaced. README then rewritten for discovery (pitch, AI-guided setup prompt with frontloaded questions, customisation prompts); commit `68d7372`. All pushed, no open PRs, tree clean.
- Decision: manual-reset **expiry dates are not available** (Codex `wham/usage` and T3's cache give counts only); the card shows counts. Owner may know another source (e.g. whatever T3's "Use reset" shows).
- Validation: firmware build 45% flash, hash-verified flash, framebuffer inspected (`build/messages-ui4.png`). No tests run (owner declared none needed); nothing covers `tz`.
- Open: (1) run the README's AI setup prompt once on a clean checkout (never executed end to end; it would reflash). (2) Owner review of README tone/claims. (3) Add a unit test for `tz`. (4) Earlier items below (console Antigrav source, Claude pool 7d check, Flash 0.41% rounding) still stand.

# Handoff addendum — Antigrav cooldown label and weekly source (2026-11-05)
- Finding: the Antigrav tile's amber "COOLDOWN" was the soonest 0% window across all pools and both accounts' average, here the Claude pool's `3p-weekly`, not the Gemini weekly (97.7 h, correctly outside the 24 h burn pile). Verified against live CPAMC buckets and the owner's agy `/usage` (Gemini weekly 97h, Argon 93h, 5h 44m all match).
- Done (firmware, flashed to COM6, pushed; commits `c87ed01`..`b5703b7`, last capture `build/cd-plain.png`): the multi tile's top-right is now **only Flash's soonest 7d cooldown, as a bare countdown** (judged per account via `q[]`/`qz[]`, 5h ignored, `proxyCooldown(..., onlyPool=0)`). The Gemini-side "Cl/GPT" pool is labelled **Claude** (no GPT models; profile `antigravity.json`). A weekly-only pool (Argon) shows its next reset in the empty 5h line under the ring. Single-account tiles (Claude/Codex) use the same per-account weekly rule; Claude's title turned amber because one of its four accounts reads 7d 0%, unconfirmed by the owner.
- Done (service): the direct Antigrav probe also calls `retrieveUserQuotaSummary` (agy `/usage` source) for `gemini-5h`, `gemini-weekly` and Argon's weekly, falling back to models-only. 54 service tests pass (3 new, run after that change; the later firmware-only commits ran no tests). Docs: `DATA_SOURCES.md`, `UI.md`.
- Open: (1) T3's stored Antigravity login is a different Google account from the two CPAMC ones and returns only `3p-*` buckets, so the **console** Antigrav/Argon cards stay 5h-only/unknown; option: source them from CPAMC. (2) Claude pool 7d reads 50% (average of two accounts); owner should check account 2 in `/usage` to confirm it is really 0%. (3) A Flash 7d at 0.41% rounds to 0% and counts as a cooldown; tighten to true 0.00% if the owner prefers. (4) Firmware version not bumped.

# Handoff addendum — Console Codex "unsupported" fix (2026-11-05)
- Done: console Codex tile showed "unsupported". Cause: T3 names the ChatGPT account by UUID (stale cache, "unsupported"), while `snapshot._merge_codex_log_limits` only matched an account with id `codex`. Now falls back to the ChatGPT-plan Codex account with no windows when no exact id exists. Commit `7fc7c6a`; service restarted; device payload shows 5h 12% / 7d 79% (source `codex_log`).
- Expected, not a bug: API-key proxy accounts (P-Codex, P-Gemini, P-Grok, P-Claude) stay "unsupported" on the console. The Proxy view reads CPAMC and was always correct.
- Limit: log-based reading is only as fresh as the last Codex use.
- Deferred: tests (owner testing phase); no test yet for the fallback match. Optional: friendlier label or hide for API-key accounts.

# Handoff addendum — Proxy Messages card (2026-11-03)
- Done: last Proxy grid cell (under System) is a MESSAGES card. **24HR BURN PILE** lists accounts with quota left in their full-reset window (pool's longest, 7d/30d) resetting within 24 h, soonest first. **MANUAL RESETS** lists accounts with banked resets (`Codex1 x2`). Commits `aa527cf`, `0ee0c16`, `0711c64`; flashed to COM6, service restarted, framebuffer `build/messages-card.png` inspected.
- Data: service reads `rate_limit_reset_credits.available_count` from Codex `wham/usage` (profile key `reset_credits`) and sends per-group `rc` array (sector order, -1 unknown) on the proxy line. Counts available, not `applicable_available_count` (owner OK).
- Update 2026-11-11: banked-reset expiry now shown. `wham/usage` has counts only, but Codex `wham/rate-limit-reset-credits` (read-only GET via CPAMC `api-call`; never call `/consume`) lists each credit with `expires_at`. The service sends the soonest per account as `g[].rx` and the Messages card shows `expires M/D`. Proxy account poll is now 5 s and the proxy line is sent every 3 s. Firmware flashed to COM6, service restarted, capture `build/manual-reset-expiry.png`. Tests not run. Claude reports no manual resets.
- Deferred: automated tests (owner testing phase); no test yet for `rc` in `pool_groups`. Firmware version not bumped.

# Handoff addendum — commit identity cleanup (2026-11-03)
- Cause: agent sessions on 2026-10-27/28 committed with invented emails (`zech@users.noreply...`, `197633046+agricidaniel@users.noreply...`), so GitHub credited users `zech` and `kglxeee` (ID 197633046). Only collaborator is zdhoward; no outside contributions.
- Fixed: `git filter-repo --mailmap` rewrite of remote branches and tags; force-pushed `main` (`ac27eb6`), v1.14.1, v1.15.0, v1.15.1. All main commits now use `3210164+zdhoward@users.noreply.github.com`. Global CLAUDE.md/AGENTS.md/GEMINI.md now forbid overriding commit identity; synced.
- Caution: local T3 worktree branches still hold pre-rewrite history; rebase onto new `main` before merging or pushing any of them.

# Current handoff — v1.16.0 (2026-11-06)
- v1.16.0 released: Proxy header clock (`ts` + new `tz`), redesigned Messages card. Firmware 1.16.0 flashed to COM6, service restarted. Open: manual-reset expiry dates have no known data source (counts only); no test covers `tz`. Tests deferred.

# Previous handoff — v1.15.1 patch (2026-11-03)
- v1.15.1 released (service-only): 5h forced to 0% left when 7d exhausted (tiles + proxy rings), Antigravity earliest-reset fix. 51 tests pass, service restarted, ESP32 acking. No open PRs. Next: owner visually confirms the Codex ring on the device; firmware still 1.15.0.

- Owner authorized public GitHub release and accepted the installed account-sector spacing. Release target is `v1.15.0` on `main`; release URL: https://github.com/zdhoward/AIUsageMonitor/releases/tag/v1.15.0. No open PRs at wrap-up.
- **Antigravity reset fix:** Antigravity session and weekly `resets_at` now use the earliest upcoming reset across Gemini models instead of the worst model's reset, so countdowns match real refills.
- **7d exhaustion rule:** an account whose 7d window has 0% left now shows 0% left on its 5h window, on account tiles (`snapshot.build_payload`) and proxy rings (`cpamc._exhaust_short_windows`, e.g. Codex). 51 tests pass; service restarted and the ESP32 acks pushes.
- Completed: preserve both Codex accounts' live quotas, anonymous stable account ordering, equal session/weekly sectors, 10-degree gaps, aggregate figures/earliest upcoming reset captions, unknown versus zero, and recovered-account warning correction. Successful current probes supersede stale proxy error metadata; failed probes retain quota without claiming current health. No inferred refill from an elapsed deadline.
- Implementation commits: `7a977c9`, `e15856f`, `3cea6ec`; release preparation follows. Main implementation used owner-requested Terra 6.1; coordinator reviewed core diff and made the small warning/gap changes. No independent review claimed for those adjustments.
- Verification: production builds, hash-verified USB uploads and live two-Codex-account probes passed. Inspected USB framebuffers `build/multi-account-live.png` and `build/sector-gap-live.png`; public evidence is `docs/img/display-proxy.png`. Versioned build/upload logs use `build/v1.15.0-*`. Automated tests remain deferred to owner testing phase; wrap-up does not authorize them.
- Release is source-only: existing third-party obligations for prebuilt binaries remain unresolved. Optional CC0 scene pack stays on v1.14.1. Do not publish local merged firmware, private settings or art. Public push guard installed; never bypass it.
- Next: owner testing phase should cover account removal, missing readings, current auth failure/recovery, more than eight accounts and serial fallback, portrait/Rows and retained tests. T-033 items 1–4 (clipping/layout/header/provider polish) remain open; version item is completed. T-026 weather and earlier backlog remain unchanged.
- Efficiency: deployment and framebuffer inspection belong in the implementation's done criteria; the first handback left the owner waiting for installation. Reuse existing build/flash/capture scripts and report deferred tests explicitly. Token/cost totals UNKNOWN; no routing promotion justified.

## Earlier handoff

# Handoff addendum — P-Gemini drained Codex (2026-10-30)

- Cause: T3 provider `codex_proxy_gemini` ("P-Gemini") points at CPAMC. Antigravity offers no Sol/Codex models, so a P-Gemini + `gpt-6.1-sol` favorite was served by the Codex Plus account (5h 100%, 7d 90% used; 5h resets 23:38 UTC). The Antigrav "Cl/GPT" tile was correct (pool untouched).
- Fixed (outside repo, `~/.t3/userdata/settings.json`, backup `.bak-20261030`): removed that favorite; P-Gemini now hides all built-in Codex models and lists only Antigravity models.
- Open: P-Gemini has no default model in `~/.codex_cpamc`; set `model = "gemini-3.8-flash-high"` at the source and sync. Optional: CPAMC block for Codex model names from P-Gemini. Optional: relabel tile "Cl/GPT" -> "Cl/OSS".

# Handoff — CPAMC Proxy home view (2026-10-30)

## Done
- The Proxy view is the default home (firmware merged in `2e7fb8c`, service `fdca048`, xAI text and hide `14083cf` and later). Flashed to COM6, service restarted, live data confirmed by framebuffer capture (Claude, Codex, Antigrav multi tile, System card). Console stays selectable.
- Data: `service/aimon/sources/cpamc.py` polls `/v0/management/auth-files` every 5s and live usage per account through `/v0/management/api-call` every 5 min, using `service/aimon/profiles/*.json`. Keys live in gitignored `service/.cpamc.env` (CPAMC_API_KEY, CPAMC_MANAGEMENT_KEY). Serial `proxy` line every 3s; contract in .tickets/T-028.md.
- Design, research and endpoint evidence: docs/CPAMC_HOME.md. Terms: GLOSSARY.md (Proxy group, Provider profile, Usage window).
- Rate-limit/quota states never raise the danger flag. xAI is hidden (`"hidden": true`) because it reports no limit.

## Validation
Live CPAMC polls and four device captures inspected by the coordinator. Firmware build ok. Service/firmware test suites NOT run (sprint-end policy); no tests were added for cpamc.py yet.

## Next
- T-033: Antigrav bottom-line clipping, header count, Argon ring, version bump and tag, next provider (e.g. Mistral Vibe profile).
- Add retained tests for `cpamc.pool_groups`/`read_windows` with redacted fixtures at sprint end.
- Old Console T3-cache sources are effectively dead under CPAMC; decide whether to retire them.
- Still open from before: T-026 weather plan and the items listed below.

# Handoff — public releases, licensing and weather roadmap (2026-10-28)

## Session closed

- Public releases: v1.14.0 Studio/settings hardening, then v1.14.1 licensing/docs/GIF and optional CC0 scene pack. Main synchronized through weather-plan commit `5255f0f` before this closing documentation commit; no open PRs to merge. Installed firmware remains v1.14.0.
- Validation already completed: 49 service +20 Studio tests, browser settings/scene checks, production build/hash-verified flash and framebuffer inspection. Later licensing tools: compilation, scoped inventory check, production GIF rendering and archive inspection; automated tests for these tools remain deferred. No validation rerun for this docs-only close.
- Next concrete action when work resumes: select/scope T-026's provider and shared-location migration, then implement cached weather data/page before ambient weather/daylight synchronization. It is not enabled. Other open items: independent Argon quota source; PixelPatterns license provenance; exact historical procedural derivation; full binary redistribution obligations; portrait/Rows/logon/physical brightness/Wi-Fi acceptance. Optional T-020/feature ideas stay on backlog.
- Retrospective: require an evidence table with actual upstream license text/revision before writing license conclusions or acquisition tools; do not invent authors or use generic CC0 text as pack evidence. Match UI units/ranges to runtime validators before delegation. Reuse saved scripts and bounded output; paid coordination/rework cost UNKNOWN, no model promotion/savings claim. These project instructions are applied; effectiveness awaits later work.

## Next feature plan: T-026

Weather page plus optional local weather/daylight parallax synchronization is recorded in .tickets/T-026.md. Planning only. Reuse private location and solar cache, separate daylight from backlight, preserve authored/random/manual modes, and isolate network work from quota refresh/serial. Provider/deployment rights, shared-location migration and final page fields are gates before implementation. Open-Meteo is only a candidate (free endpoint currently noncommercial). Future work stays on the docket; installed behavior unchanged.

## T-025: v1.14.1 licensing/docs published

- Source notices/inventory, safe optional palette workflow and curated CC0 scene-pack builder added. Neon Pulse 8 untracked but retained locally; Git history unchanged. PixelPatterns provenance and full binary dependency/relinking review remain open.
- Five-scene README GIF uses verified CC0 layers/original Plasma/Warp and is labelled native preview. Optional archive has 16 PNGs +3 original license PDFs +README; SHA and install steps in docs/RELEASE_1.14.1.md. No firmware binary; installed firmware remains v1.14.0.
- Gemini Flash audit required correction of unsupported claims; coordinator verified correct MIT upstream sources and retained notices, fixed Git-index checking and fetch path confinement. Independent review PASS; compile/inventory/production render/archive inspection passed. Tests deferred; cost UNKNOWN.
- Published commit `0e71e0e`, tag/release [v1.14.1](https://github.com/zdhoward/AIUsageMonitor/releases/tag/v1.14.1), optional `cc0-scenes.zip` uploaded (2,539,834 bytes); public guard passed. Users extract the pack at source root and Send to display. Existing local artwork/palette/settings untouched; earlier tags retain the former palette. Firmware remains v1.14.0. Next: verify PixelPatterns at its actual source and complete binary obligations before offering prebuilt firmware/installers.

## T-024: v1.14.0 published

- Owner accepts the new wake/reset behavior and display appearance. Argon is exhausted according to owner observation, but the independent collector remains unavailable; unknown is retained. Future screensavers/transitions/audio/ticker remain on the docket.
- Studio T-020 items 1–3 implemented: Settings tab, generator sky suppression and clearer headings. New settings writes preserve unknown/private keys atomically; all POST endpoints enforce JSON and matching loopback origin/port. Corrected minutes vs seconds and brightness limits during review.
- Owner explicitly authorized release tests: 49 service + 20 Studio tests pass. Browser checks save/reload/revert/navigation and sky visibility pass with no JS errors. Main production v1.14.0 Default build and COM6 hash-verified flash pass; firmware greeting/ACKs and installed dashboard inspected. New images reviewed; docs/RELEASE_1.14.0.md records evidence/limits. Gemini Flash implemented/reviewed; Beam unavailable (free quota exhausted); independent litellm/free-review fallback PASS.
- Published main through `9411540`, tag/release [v1.14.0](https://github.com/zdhoward/AIUsageMonitor/releases/tag/v1.14.0). Public guard initially caught a synthetic test key; replaced it with a short fixture value, amended the unpushed commit, reran 20 Studio tests and guard successfully. No bypass. Remaining: independent Argon telemetry, optional T-020 items and feature backlog, portrait/Rows/logon/brightness/Wi-Fi acceptance.

## T-023: v1.13.0 installed locally

- Wrap-up: main commit `f067c9f`, local tag `v1.13.0`; no open PRs and no public push. Next: owner testing phase runs retained service tests and times near-reset saver/wake; investigate provider-side early Codex weekly reset only if it recurs using the new history. Existing Argon and T-016–T-020 backlog remains open.
- Efficiency next session: use Gemini Flash first per updated owner preference. Syntax/build checks missed two runtime regressions; keep the production payload check with nonempty cost records before flashing. Capture bounded output to local logs. Retro cost is UNKNOWN; no promotion or savings claim.

- Two-second lightweight local quota/activity reads, ten-second transcript processing, thirty-second directory discovery; aggregate cache avoids recomputation on heartbeats. Changed quotas/deadlines/activity request immediate coalesced serial pushes; network source cadences unchanged.
- `reset_warning_s` defaults to 3600: automatic Console/Details saver wakes/stays off while known available quota resets within one hour. Actual countdown stays unchanged; manual scenes/System are unaffected. Timed trigger acceptance remains pending.
- Local rotating history: `logs/quota_history.jsonl` and `.1`, only changed quota/deadline measurements; early drops flagged. No credentials/transcripts. Failed writes back off sixty seconds. Initial unseen baseline is not recorded.
- Default build and COM6 hash-verified flash passed; service restarted and reports ok=1/warn=3600/five accounts, firmware 1.13.0 and serial ACKs. Coordinator inspected `build/t023-live.png`; normal five-card dashboard. Build/flash logs: `build/t023-installed-build.log`, `build/t023-flash.log`.
- DeepSeek implementation, Beam + Gemini Flash reviews; coordinator corrected review regressions. Syntax/scope checks passed. Automated tests deferred under sprint-end policy. Cost UNKNOWN; shadow local-jev timed out/Laya abstained. No public push: GOALS requires owner publication approval. Remaining earlier backlog retained below.

## Previous handoff

## Current session: T-022 installed, Argon collection still open

- Main commits: `d28df0a` ticket, `0f76d89` 60-second default idle, `123cf9b` direct Gemini quota and pinned layout, `82d56bd` white weekly countdown below 24 hours. No open PRs (`gh pr list` returned none). No public push: GOALS requires owner publication approval. No new release tag/version; installed firmware still identifies as 1.12.0 while exact Argon work is incomplete.
- Root cause: T3's Antigravity cache reports Claude/GPT shared 3p quota. Direct read-only Google fetchAvailableModels now supplies Gemini quota using the existing T3 login; no credential/state files modified. Five-minute polling, bounded requests, in-memory token, original measurement time retained on failures. No weeklyQuotaInfo is currently returned, so weekly is unknown rather than borrowing 3p data. See service/aimon/sources/antigravity.py and docs/DATA_SOURCES.md.
- Display: A/Codex/Antigrav top, B/blank/Argon bottom. Argon is a real separate card but unknown: gemini-4-argon is absent from this token's model list. Do not substitute family quota or infer current quota from 429 logs. Exact agy gateway/quota source is the next research task; previous read-only cloudcode probes did not expose it.
- Default Console/Details idle delay is now 60 seconds; firmware fallback also 60 seconds. Grid weekly reset countdown turns white only for a known future reset below 86400 seconds; at/above a day, unknown, and due remain muted. Weekly rings and percentages keep existing colours.
- Production evidence: Default builds passed, COM6 flash hash verified, main service restarted and feeds five accounts. Coordinator inspected build/t022-console.png and build/weekly-white-live.png. Final build: 584055 bytes flash / 88608 bytes static RAM; logs build/weekly-white-build.log and build/weekly-white-flash.log. Live weekly deadlines exceed one day: highlighted state is not visually verified. Timed 60-second transition, portrait, Rows/Studio, and broader pending acceptance remain unverified. Automated tests NOT run: wrap-up does not declare sprint end under owner policy.
- Source review: Beam PASS; HIGH-risk second free-review unavailable (ECONNREFUSED), not counted as a pass. Coordinator inspected critical logic and separated Argon from family aggregate, cleared retained readings on profile change, bounded cadence/timeouts. Shadow routing capture omitted; paid cost UNKNOWN. No promotion/savings claim.
- Next concrete actions: locate exact agy Argon quota source without model requests; obtain Gemini weekly only if provider actually reports it; owner testing phase should run retained fixtures and verify <24h countdown colour, 60-second saver timing, missing-provider layout, Rows/portrait and existing due-quota saver behavior. Existing unrelated T-016 through T-020 backlog below remains open.
- Efficiency next session: read this section and T-022 first; use narrow source ranges. Record routing shadow before dispatch, and use the existing verifier for source/review evidence; do not reconstruct a large session transcript or treat unavailable review as PASS.

## Previous session (2026-10-26)

## Current session: v1.12.0 compact home

- Delivered on `main`: `3780f9a` adds the optional grid, preserves Rows, enables Default/Grid and includes Gemini/Antigravity T3 quota caches. Wrap-up commit versions this as v1.12.0. No open or thread-linked PRs. Public publication remains subject to the owner's approval rule in GOALS.md; no push in this session.
- Owner refinement: Session/5h uses the larger outer ring for detail; Weekly stays yellow on the inner ring. Both percentages and reset countdowns remain visible. Current live setup is two Claude accounts (A/B), Codex and Antigravity. No local configuration or credentials were replaced.
- Six-account capacity: 3x2 landscape, 2x3 portrait. Only the first six service accounts are stored; no paging. Future providers still need a compatible collector source. Grid uses service display names; stable account IDs remain future work.
- Evidence: successful production builds and hash-verified flashes; `build/t013-final-build.log`, `build/t013-final-flash.log`, `build/console-grid.png`. Coordinator inspected the four-account framebuffer, including 100% next to multi-day captions; owner liked the layout. Final versioned build/flash evidence is `build/v1.12.0-build.log` and `build/v1.12.0-flash.log`.
- Source review: free reviewer found unreachable paging and a calculated text-fit risk. Removed dead paging and corrected docs; actual framebuffer resolves text fit for the current 5h/7d windows. No second independent pass claimed. Automated tests remain deferred under sprint-end policy. Studio selector is wired but click/save/reload and portrait/Rows runtime checks remain pending.
- Tracking: compact-grid ticket is now [T-021](.tickets/T-021.md); dispatch/scoreboard records historically used T-013, already allocated to profiles in the index. Earlier backlog below is retained.
- Next: owner testing phase should cover Rows/Grid save/reload, portrait, six-account/unknown/stale cases and the existing due-quota saver trigger. Then consider explicit overflow handling and provider/account abbreviation configuration. Publication needs owner approval; do not bypass the public push guard. No release tests were implied by this wrap-up.

## Previous handoff: v1.11.1 (2026-10-25)

## Settings review (2026-10-25)

- `docs/SETTINGS_REVIEW.md`: every scene reviewed by local `gemma4:e4b`, checked against `scripts/settings_audit.py`. Only dead controls: sky colours on the 12 generator scenes.
- Follow-ups are [T-020](.tickets/T-020.md). The owner wants each task done in its own session to keep context small.
- Other open items: T-018 owner questions, optional full-history scan of the other public repos, delete the art backup when satisfied, sprint-end tests.

## Latest session: due-quota screensaver suppression

- Implemented and flashed **v1.11.1**, Default profile, COM6. Commit `c5d4858` and tag `v1.11.1` are pushed on `main`; no open PRs.
- `hasDueAvailableUsage` in `firmware/AIUsageMonitor/ui.cpp` checks every reported account/window using the same elapsed reset countdown as the caption. Known usage of 0–99% used with a due reset blocks automatic saving and wakes an active saver, including when usage-change waking is disabled. Unknown values and 100%-used windows do not block it.
- Validation: production build passed (583,159 bytes flash / 87,984 bytes static RAM), upload hash verified, and actual framebuffer captures inspected. `build/screensaver-build.log`, `build/screensaver-flash.log`, `build/screensaver-due.png` and `build/screensaver-dashboard.png` are local evidence. The 31-second capture showed the normal saver; live data had no qualifying due window. The final capture restored Console. These captures do **not** verify the new due trigger.
- Next: at the owner's testing phase, feed a known due window below 100% used and confirm Console/Details remain awake beyond 30 seconds and wake from an active saver. Also check unknown/100%-used exclusions and a deadline crossing. Broader existing acceptance stays open in `docs/SCREENSAVER.md`; automated tests were not run this session.
- Existing scene/audio/stock backlog is unchanged; see the previous session below and `.tickets/README.md`.

## Latest session (v1.8.0 – v1.11.0)

`main` and tags up to `v1.11.0` are **pushed** to the public GitHub repo. The owner wants it public as portfolio work, with code and the system only. Firmware 1.11.0 is flashed on COM6 with the **Default** profile, and the service is running. No open PRs. Details are in [PROJECT_LOG](docs/PROJECT_LOG.md); the owner's decisions are in [GOALS](GOALS.md).

- **Profiles (v1.11.0):** Default (Console → System → Parallax; Console sleeps to the face), Dev (all originals) and Dev (themes) (all theme shifts). Only Console is a required page. Regenerate the scene lists by rerunning the generator logic if the library changes. The Dev profiles list scenes explicitly, so new scenes must be added to them.
- **Random weather (v1.11.0):** `"weather": "random"` on a playlist (`withWeather` in `ui.cpp`, Studio checkbox in `playlists.js`). Confirmed on the display: Miami Drive got snow.
- **Long-press home:** holding for 0.7 s jumps to the Console (`uiGoHome` in `ui.cpp`, `pollTouch` in `AIUsageMonitor.ino`, `UI_HOME_PAGE`/`UI_HOLD_MS`). The owner confirmed it on the display.
- **Footer:** a link dot (green; amber when no payload for 30 s; red on a source error) plus `Updated <newest reading age>`. A stale account is shown only by its card's `STALE` label (60 min, `limits_stale_s` / `CLIENT_STALE_S`). T3 re-polls Claude quota only every few minutes; the serial link is healthy.
- **Account names:** unmatched names (the owner's T3 `A`/`B`) fill the Claude rows in order (`slotIndex`).
- **SVG (v1.9.0):** `asset_convert.py` rasterizes SVGs with `resvg-py` (`pip install resvg-py`). The Images page rotates `"image": true` manifest entries every 10 s. The owner's logo is the test case.
- **Studio UX (v1.10.0):** unsaved chip, ↑/↓ reorder, focus outlines, theme badges, library counts, auto-capture. The "display" wording is now consistent.
- **Validation:** builds at 44% flash, with display screenshots after each flash and Playwright checks of the Studio (the T3 preview snapshot times out, so use Playwright with Edge). No automated tests were run (sprint-end rule).
- **Public repo hygiene (owner rule):** no art, no personal data.
  - Art is local and git-ignored: the owner's GIF, logo, scene `src/` and previews, `assets/manifest.json`, and the generated `assets_gen.*` / `scenes_gen.*`. A clean clone builds at 33% flash: missing art is skipped, and the Images and City pages show hints.
  - The owner's location lives only in the ignored `service/aimon.config.json`; the code defaults are a Greenwich placeholder.
  - Before the first push, the 74 unpushed commits were rewritten with `git-filter-repo` (`python -m git_filter_repo`) in a scratch clone to drop art and scrub paths, username, email and location. They were then pushed as a fast-forward with no force.
  - Backup of the pre-rewrite state: the sibling folder `AIUsageMonitor-art-backup-20261025/` next to the repo (art, generated files and a git bundle). Delete it once satisfied.
- **Before each push:** scan the outgoing diff for personal paths, location, emails, keys and new art.
- **Blockers:** tests are pending sprint end.
- **Next:** hold-progress feedback (optional); a stable slot id per account from the service; flash-size gate; T-017, T-016, T-018 (audio visualizer plan, owner questions open) and T-019 (stock ticker idea).

## Previous session (v1.6.0)

`main` is tagged `v1.6.0` (local only; not pushed). Firmware 1.6.0 is flashed on COM6 with the Default profile. The service is running with the fix. No open PRs.

- **Fix:** the display had stopped updating. A Studio pause cleared the serial handle while the serial thread was writing, and the uncaught error killed that thread silently. `service/aimon/serial_link.py` now uses a local handle and catches everything.
- **System page** (`system`, after Details in the default profile) shows CPU, RAM (used/total), GPU, disk read/write and download/upload. There are no graphs, and values ease on the device.
  - `service/aimon/sysstats.py` samples with psutil, plus GPU from Windows PDH "GPU Engine" counters via ctypes.
  - The sample is sent as a separate 1 Hz `{"t":"sys",...}` line; firmware routes it in `pollSerial` to `parseSys`.
  - The page is `drawSystem` in `ui.cpp`.
- **Validation:** builds at 44% flash, and a device screenshot is in `docs/img/system-page.png`. Smooth motion is not yet confirmed by the owner. No tests were run (sprint-end rule), and no unit test covers the new sampler or the pause race.
- **Next:** confirm the easing feel (the 250 ms constant in `drawSystem`). Optionally add a regression test for pause-during-write in `service/tests`.
- **Page indicator** (`bfbfa92`): up to 6 pages show dots; beyond that `drawDots` shows a "3 / 19" counter over a thin position track. Flashed and captured on the device. Possible follow-up the owner may want: grouping pages into sections (swipe between groups, tap within one).
- **Not mine, left alone:** uncommitted `profiles/default.json` edits from another session (they were included in the last flash, so the device now has 19 pages) and the untracked `assets/img/`.

## Previous session (v1.5.0)

Delivered in v1.5.0 (details in [ASSETS](docs/ASSETS.md), [plan](docs/SCENE_LIBRARY_PLAN.md), [project log](docs/PROJECT_LOG.md)):

- **Assets:** `scripts/asset_convert.py` converts GIF/PNG/Aseprite to RLE RGB332. `anim.cpp` is the player. The Images page plays a GIF; the City page is `city.cpp`.
- **Scene engine:** `scene.cpp`, built from `scripts/scenes.py`:
  - parallax layers, effects (stars, rain, snow, lightning behind layer N), themes, theme variants and smooth theme cycles;
  - Lospec palette themes in `assets/themes/`;
  - generators: patterns, plasma, warp, matrix, fire, lava, aurora, life, ripple, fireworks, videoeq, spectre.
- **Pages:** every page is compiled in. A profile chooses the tap order, `scene:<id>` pages, up to 16 playlists (`playlist:<id>`, firmware ids 200+), the screensaver target and ring colours. Generated files: `profile_gen.h` and `playlists_gen.h` (both git-ignored).
- **Serial commands:** `!SHOW <page|scene|playlist-n>`, `!SCENES`, `!PERF`, `!TUNE <hex>|off`. The tune format is in `firmware/AIUsageMonitor/tune.h`.
- **Scene Studio** (`Scene Studio.cmd` or `python -m studio`; test instances use `--port 8799`):
  - tabs: Layout, Screensaver, Playlists, Library (gear settings, import, Lospec browser), Display;
  - previews come from the native DLL (`studio/native/build.ps1`, MSVC), at about 48 fps;
  - **Live on device** sends unsaved edits to the display.
- **Library:** 23 entries in `assets/library/`.

## Measured

- Flash use is 574 KB (43%). Static RAM is 85 KB; 184 KB heap is free during scenes.
- Scenes run at 43-68 ms per frame on the device.
- The native preview renders a frame in under 0.2 ms.

## Not done / blockers

- Automated tests: none run (owner's sprint-end rule). The service suite is `python -m unittest discover -s tests -t .` from `service/`.
- Never observed on the device: the screensaver taking over by itself (active usage keeps waking it).
- Untested: portrait rotation for scenes.
- No flash-budget gate in the build.
- `assets/gif/angry_skele.gif` has an unknown license. Confirm it before any push; the repo is public.
- Third-party packs in `assets/sprites/` are git-ignored. Only CC0 art is committed.

## Next actions

1. T-017: VJ transitions between playlist scenes, plus more effects (boids, radar, reaction-diffusion; cracktro, beams).
2. T-016: classic screensavers (3D Pipes, Maze, Mystify) as generators.
3. Port `city.cpp` onto the scene engine so the city can be edited in the Studio.
4. Add a flash-budget check to `build.ps1 -Profile`.

## Commands

- Build/flash: `scripts/build.ps1 -Profile default`, then `scripts/flash.ps1`. Convert art first with `python scripts/asset_convert.py --profile default`.
- Native preview: `powershell -File studio/native/build.ps1`.
- Capture: `python scripts/screenshot.py --out shot.png`, or the Studio's Display tab.
- Keep sessions short: this one reached a 612k-token context (see the retro in `~/.agents/retro/LOG.md`).
