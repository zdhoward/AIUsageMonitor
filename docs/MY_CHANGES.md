# My changes

| File | What and why | Date |
| --- | --- | --- |
| service/aimon/sources/cpamc.py, service/tests/test_cpamc_freshness.py, docs/PROTOCOL.md, HANDOFF.md, docs/MY_CHANGES.md | Recheck rejected Claude accounts every 15 minutes so an early reset clears the limit instead of waiting for the reported deadline. | 2026-12-19 |
| service/aimon/sources/cpamc.py, service/tests/test_cpamc_freshness.py, firmware/AIUsageMonitor/ui.cpp, docs/PROTOCOL.md, HANDOFF.md, tasks/lessons.md, docs/MY_CHANGES.md | Stop Proxy countdowns and the burn pile from hiding a cached account's sooner reset, keep over-limit Claude accounts current, and log failed quota probes. | 2026-12-19 |
| service/aimon/sources/cpamc.py, service/tests/test_cpamc_freshness.py, firmware/AIUsageMonitor/model.cpp, firmware/AIUsageMonitor/model.h, firmware/AIUsageMonitor/ui.cpp, docs/PROTOCOL.md, tasks/todo.md, tasks/lessons.md, HANDOFF.md, docs/PROJECT_LOG.md, docs/MY_CHANGES.md | Keep Proxy percentages and reset notices useful when some accounts lose quota access, and record the deployment and unattended refresh. | 2026-12-04 |
| HANDOFF.md, docs/PROJECT_LOG.md, docs/CPAMC_HOME.md, tasks/todo.md, docs/MY_CHANGES.md | Reconcile the deployed serial and quota fixes, live verification and the remaining rollover observation. | 2026-12-02 |
| service/aimon/sources/cpamc.py, service/tests/test_cpamc_freshness.py, docs/PROTOCOL.md, docs/MY_CHANGES.md, tasks/todo.md, tasks/lessons.md | Show confirmed Claude limits as current quota through their reset and verify the display. | 2026-12-02 |
| service/aimon/sources/cpamc.py, service/tests/test_cpamc_freshness.py, docs/PROTOCOL.md, tasks/todo.md, docs/MY_CHANGES.md | Defer Claude quota probes until CPAMC's confirmed reset and expose the deadline in health status. | 2026-12-02 |
| service/aimon/serial_link.py, service/tests/test_serial_link.py | Keep USB reconnect deadlines fixed and cover failed opens and writes with an offline clock. | 2026-12-02 |
| scripts/attribution_guard.py, docs/recipes/contributor-attribution.md | Check history introduced by new remote refs while preserving the full-history audit. | 2026-12-02 |
| service/aimon/sources/cpamc.py, service/aimon/server.py, service/tests/test_cpamc_freshness.py, docs/PROTOCOL.md, docs/SETUP.md, docs/MY_CHANGES.md, tasks/todo.md | Report anonymous quota rate limits and retry deadlines and record verification. | 2026-12-02 |
| service/aimon/sources/cpamc.py, service/tests/test_cpamc_freshness.py, tasks/todo.md, docs/MY_CHANGES.md | Honor quota Retry-After per account and verify polling, recovery and the live Proxy page. | 2026-12-02 |
| service/aimon/config.py, service/aimon/server.py, service/aimon/sources/cpamc.py, service/aimon.config.example.json, service/tests/*, docs/DATA_SOURCES.md, docs/SETUP.md, HANDOFF.md | Antigravity quota calls off by default (no Google calls with agy's login) to avoid another account suspension; fix stale T3LimitsTests fixtures. | 2026-12-01 |
| GOALS.md, docs/PROJECT_LOG.md, tasks/todo.md, HANDOFF.md | Wrap up active T3 Antigravity instance tracking and record manual-switch decision. | 2026-11-29 |
| service/aimon/sources/antigravity.py, service/aimon/sources/cpamc.py, service/tests/test_service.py, service/tests/test_cpamc_freshness.py, docs/DATA_SOURCES.md, service/aimon/profiles/README.md, HANDOFF.md | Track only the enabled T3 Antigravity instance (`sha256(instanceId)`), prefer `antigravity-oauth-token` without refreshing `agy`-managed tokens, and omit disabled instances cleanly. | 2026-11-29 |
| HANDOFF.md | Record scheduled-task ownership, live cutover, and the watchdog verification. | 2026-11-29 |
| docs/PROJECT_LOG.md | Record the duplicate-launch cause and the shipped lifecycle behavior. | 2026-11-29 |
| scripts/service.ps1 | Route installed-service lifecycle commands through Task Scheduler and suspend the watchdog on intentional Stop. | 2026-11-29 |
| docs/SETUP.md | Document scheduled-task ownership and migration from a standalone monitor. | 2026-11-29 |
| tasks/todo.md | Record service cutover and verification. | 2026-11-29 |
| scripts/attribution_guard.py | Reject AI attribution at commit and push; prepare verified history cleanup. | 2026-11-21 |
| .github/workflows/attribution.yml | Audit history in CI to catch attribution from other clones and merges. | 2026-11-21 |
| docs/recipes/contributor-attribution.md | Document safeguards and safe historical cleanup. | 2026-11-21 |
| docs/recipes/README.md | Index the attribution maintenance recipe. | 2026-11-21 |
| tasks/todo.md | Record contributor cleanup plan and verification. | 2026-11-21 |
| tasks/lessons.md | Record the recurring AI credit problem and prevention. | 2026-11-21 |
| docs/MY_CHANGES.md | Track this maintenance change. | 2026-11-21 |
| scripts/service.ps1 | Remove a machine path from the scheduled-task description so the privacy guard permits publication. | 2026-11-21 |
| HANDOFF.md | Record published cleanup, validation, backup and continuation; retain earlier backlog. | 2026-11-21 |
| docs/PROJECT_LOG.md | Record cleanup outcome and retrospective. | 2026-11-21 |
| tasks/todo.md | Plan and record the requested Antigravity live reliability check. | 2026-11-22 |
| docs/MY_CHANGES.md | Track the live-check documentation. | 2026-11-22 |
| .tickets/T-034-quota-freshness.md | Specify the bounded Neon collector pilot and freshness contract. | 2026-11-22 |
| service/aimon/sources/cpamc.py | Separate quota observation age from connection polling, retain failed readings as stale, and isolate parser failures per account. | 2026-11-22 |
| service/aimon/server.py | Expose safe proxy freshness and quota failure in health/status. | 2026-11-22 |
| service/aimon/profiles/antigravity.json | Keep daily quota authority on failure; allow genuinely optional third-party/Argon buckets. | 2026-11-22 |
| service/aimon/profiles/claude.json | Allow plans without a weekly window. | 2026-11-22 |
| service/aimon/profiles/codex.json | Allow valid single-window Free plans. | 2026-11-22 |
| service/tests/test_cpamc_freshness.py | Cover retained observations, failure/recovery, parser isolation, plans, age and health. | 2026-11-22 |
| firmware/AIUsageMonitor/model.h | Store separate proxy/group quota freshness with legacy compatibility. | 2026-11-22 |
| firmware/AIUsageMonitor/model.cpp | Parse optional quota age and stale fields. | 2026-11-22 |
| firmware/AIUsageMonitor/ui.cpp | Show STALE and true quota age, including independent aging after the stream stops. | 2026-11-22 |
| profiles/my.json | Preserve the installed default layout on the personal branch when rebuilding. | 2026-11-22 |
| docs/PROTOCOL.md | Document freshness fields, failure retention, health and optional windows. | 2026-11-22 |
| tasks/lessons.md | Record the correction that connection activity cannot establish fresh quota. | 2026-11-22 |
| tasks/todo.md | Record implementation, verification and Neon pilot outcome. | 2026-11-22 |
| HANDOFF.md | Record installed freshness behavior, evidence and pilot limitations. | 2026-11-22 |
| docs/PROJECT_LOG.md | Record the verified fix and blocked Neon attempt. | 2026-11-22 |
| .tickets/T-035-short-eta.md | Specify the bounded Neon ETA task and boundary behavior. | 2026-11-22 |
| .tickets/T-036-claude-reset-parser.md | Specify read-only Claude reset inventory parser and pilot. | 2026-11-22 |
| service/aimon/sources/claude_resets.py | Parse usable reset count and earliest known expiry without identifiers. | 2026-11-22 |
| service/aimon/profiles/claude.json | Request the opt-in read-only reset inventory with usage. | 2026-11-22 |
| service/aimon/sources/cpamc.py | Wire Claude inventory into existing per-account reset count/expiry payload. | 2026-11-22 |
| service/tests/test_claude_resets.py | Cover inventory schema, unknown/zero and expiry boundaries. | 2026-11-22 |
| service/tests/test_cpamc_freshness.py | Verify inventory integration and unknown counts without affecting quota. | 2026-11-22 |
| firmware/AIUsageMonitor/ui.cpp | Highlight short 5h ETA, prioritize credit expiry and retain visible overflow reminders. | 2026-11-22 |
| scripts/cpamc_callback_bridge.py | Forward only local Claude/Codex final OAuth callback hops to configured CPAMC. | 2026-11-22 |
| scripts/cpamc-callback-bridge.ps1 | Install/remove the headless limited-user callback bridge logon task. | 2026-11-22 |
| service/tests/test_cpamc_callback_bridge.py | Verify loopback/path isolation, query privacy, no redirects and invalid-target health. | 2026-11-22 |
| docs/CPAMC_LOGIN.md | Explain provider versus management redirects, installed workaround and Neon evidence. | 2026-11-22 |
| docs/CPAMC_HOME.md | Link current setup/callback and reset-credit behavior. | 2026-11-22 |
| docs/PROTOCOL.md | Document Claude rc/rx and short ETA/expiry indicators. | 2026-11-22 |
| tasks/todo.md | Record supported behavior, exact live results and setup findings. | 2026-11-22 |
| tasks/lessons.md | Record workload-specific Neon checks and separate callback authority. | 2026-11-22 |
| HANDOFF.md | Record installed credits/ETA/callback behavior and explicit validation limits. | 2026-11-22 |
| docs/PROJECT_LOG.md | Record display verification, CPAMC update and bounded Neon failures. | 2026-11-22 |
| .tickets/T-037-neon-setup-check.md | Specify real tool-agent acceptance of the supported isolated Neon client configuration. | 2026-11-22 |
| tasks/lessons.md | Record the owner's correction to start from the documented standard integration. | 2026-11-22 |
| tasks/todo.md | Track supported Neon setup and actual acceptance evidence. | 2026-11-22 |
| docs/CPAMC_LOGIN.md | Replace quota guesses with documented client configuration and bounded evidence. | 2026-11-22 |
| scripts/check_neon_setup.py | Neon-authored read-only setup checker; parent clarified structural-rule validation wording. | 2026-11-22 |
| HANDOFF.md | Record verified supported Neon configuration, cached-process restart and acceptance limits. | 2026-11-22 |
| docs/PROJECT_LOG.md | Record accepted real Neon task and owner's process correction. | 2026-11-22 |
| HANDOFF.md | Reconcile routing policy, live health, sync, publication and remaining validation limits at wrapup. | 2026-11-22 |
| tasks/todo.md | Record wrapup checks and branch publication tracking. | 2026-11-22 |
| docs/PROJECT_LOG.md | Record wrapup and evidence-based retrospective. | 2026-11-22 |
| scripts/service.ps1 | Add a 5-minute watchdog trigger (IgnoreNew) so the service returns after an outside kill. | 2026-11-22 |
| tasks/lessons.md | Record how the service was killed by another session and how to trace it. | 2026-11-22 |
| HANDOFF.md, docs/PROJECT_LOG.md, tasks/todo.md | Record the service-kill cause, watchdog, magi sync and branch merge. | 2026-11-23 |
| service/aimon/sources/t3_limits.py | Filter T3 proxy (*_BASE_URL) and orphaned/disabled caches off the Console page. | 2026-11-26 |
| scripts/cpamc-callback-bridge.ps1 | Add 5-minute watchdog trigger (IgnoreNew) so the callback bridge recovers after an outside kill. | 2026-11-27 |
| service/aimon/server.py, scripts/cpamc_callback_bridge.py | Disable allow_reuse_address on Windows so duplicate instances cannot bind ports 8797/8317 alongside the running one. | 2026-11-27 |
| tasks/todo.md, HANDOFF.md | Update catchup ledger (A5 done, O9 wording updated for Argon retirement) and session handoff. | 2026-11-27 |
| tasks/todo.md, GOALS.md, HANDOFF.md | Close O4 and O9 (keep Console Antigrav card as is) per owner decision. | 2026-11-27 |
| docs/PROJECT_LOG.md, docs/CPAMC_LOGIN.md | Record 2026-11-27 wrapup, watchdog trigger, and Windows exclusive bind behavior. | 2026-11-27 |
| service/aimon/sources/cpamc.py, service/aimon/server.py, service/aimon/profiles/antigravity.json, service/aimon/profiles/README.md, docs/DATA_SOURCES.md | Read the Antigrav Proxy group directly with T3's Antigravity login (`"direct": "t3"`) instead of CPAMC api-call; CPAMC Antigravity auth files ignored and disabled after Google suspended a proxied account. | 2026-11-27 |
