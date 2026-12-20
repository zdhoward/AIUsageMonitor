# Lessons

- 2026-12-04: **When the display goes stale, verify the next live quota refresh.** A clearer badge is secondary to current readings. Check enabled accounts against upstream quota responses and confirm the physical display receives fresh values after a scheduled poll. Keep cached and current readings distinguishable when only part of a pool refreshes.

- 2026-11-22: **Start integration repairs from the supported setup.** When an
  owner asks to make a standard proxy integration work, consult official client
  setup guidance and apply its normal configuration before spending many calls
  bisecting backend behavior. Keep diagnostics bounded and switch promptly when
  the owner asks for a simpler documented route.

- 2026-11-22: **Test the workload, not just the quota or tiny reply.** Neon can
  return200 for a tiny exact-model chat while the tool-agent route receives
  Google RESOURCE_EXHAUSTED. Keep availability failures separate from code quality,
  perform bounded recovery checks after an update, then stop retrying.
- 2026-11-22: **API host and OAuth callback target are separate.** CPAMC can listen
  on Tailscale while its final browser hop remains hardcoded to loopback. Verify
  both listeners before blaming the saved address or replacing provider redirects.

- 2026-11-22: **A successful connection is not a successful quota refresh.**
  Preserve each last-good quota timestamp across failures, expose failed/overdue
  readings on the physical display and in health, and test failure plus recovery.
  Fresh account-list polls and USB ACKs must never make retained numbers look new.

- 2026-11-21: **AI credit returns unless enforced.** Do not add AI author or
  co-author identities. Install the repository attribution hooks, preserve the
  public push guard, and audit incoming history in CI. Check commit messages as
  well as author metadata; the contributor API alone can miss AI trailers.

- **Apply the owner's scope literally, first time.** "Soonest 7d cooldown" was first delivered as a label on a counter that still included 5h windows, so it needed three more rounds (7d only, per account, Flash only). When a display rule is named, enforce every part of it in the first change and capture the screen against that rule.
- **Cooldowns are per account.** A pool-average percentage hides one exhausted account behind a healthy one. Use `q[]`/`qz[]` (per-account remaining and reset) for any "is something exhausted" test; use the average only for rings.
- **Check which account a credential belongs to before blaming the parser.** T3's stored Antigravity login is a different Google account from the two CPAMC ones and returns only `3p-*` buckets. The Proxy view (CPAMC) holds the real Gemini numbers. Compare against live CPAMC output and the owner's `/usage` before changing code.
- **A service restart empties the proxy screen for ~30-45 s.** Wait, then capture; do not read the "Waiting for proxy data" frame as a failure.
- **Never write a test result before the run.** A "now run the suites" turn was followed by "all green, 56 and 29" with no test call, and the counts were copied into docs. They happened to match when run, but run first, then report and document the numbers.
- **Release means a version decision, not just a tag.** `FW_VERSION` only changes when firmware is rebuilt and flashed; a service/Studio/docs-only release leaves it alone and says so in the notes. On Windows Git Bash, `gh --notes-file <(...)` fails; write the notes to a real file first.
- **Test failed-path side effects, not only results.** The updater left a backup tag after a failed update, so "Undo" would have restored the current state. For any flow that creates a rollback point, assert it is removed on failure.
- **Strip invisible characters from doc edits.** A zero-width space landed inside an identifier in `DATA_SOURCES.md`; after doc edits run `git grep -n -P "[^\x00-\x7F]" -- <files>` (plain `grep -P` fails in Git Bash and the shell wrapper turns it into a match-all).
- **A health line is not a block.** A catchup run stopped with automatable work open because the session hook said "all pools exhausted" (a stale week-old status file). When delegation lanes look unavailable, do the auto items inline and say why; only owner-only items may remain at report time.
- **Check the repo before trusting a handoff "open" note.** The "no test covers `tz`" item had been fixed in v1.17.0; grep tests before queueing work from handoff text.
- **Narrow a drawing change to the case that needs it.** Skip the outer ring only when a tile has just a weekly window (`ow || !iw`); pools with neither window still draw their dashed placeholder.

- 2026-11-10: Do not call a provider quota reading "matching" without cross-checking CPAMC `cooldowns`/429 status. Google reported Argon 100
- 2026-11-10: Do not call a provider quota reading "matching" without cross-checking CPAMC `cooldowns`/429 status. Google reported Argon 100 percent while both accounts were in quota cooldown; a 429 cooldown outranks the quota endpoint. Say so plainly when an earlier claim was wrong.
- 2026-11-10: CPAMC account priorities (reset-ordered routing, dry-run + scheduled apply) are NOT managed in this repo; that automation lives in the Global-Project-Management project. When the owner asks about CPAMC priorities, read live /v0/management/auth-files (higher number is tried first) and coordinate with the GPM thread instead of building a second tool here.
- 2026-11-12: **Machine-specific endpoints never go in tracked code.** A moved service address (CPAMC on Tailscale) became a `CPAMC_URL` setting read from env or the gitignored `service/.cpamc.env`, with a loopback default. Before pushing, grep the diff for the real address.
- 2026-11-12: **A 401 after a move may be a rotated key, not a routing fault.** Probe `/v1/models` (API key) and `/v0/management/*` separately and compare config hash against a backup (equality only, never print secrets) before concluding. The CPAMC config stores a bcrypt hash, so the plaintext cannot be recovered: request it with `request_secret` and say which key is needed (management key, not the API key).
- 2026-11-12: **Heredocs to inline interpreters are blocked by a hook.** Write a small `.py` file with the Write tool (outside the repo) and run it by path; do not build scripts with `printf` (escapes get mangled).
- 2026-11-13: **Never write a local drive path into tracked notes, even in an intermediate commit.** The public push guard scans every commit, not the final diff, so a path fixed in a later commit still blocks the push. Name backup folders as "the sibling folder `<name>`".

## 2026-11-13: account names are personal data in a public repo
- The pre-push scan looked for `@gmail` only; an account name without the domain (written in HANDOFF to point the owner at an account) still tripped the public-push guard.
- Rule: in tracked files, refer to accounts by position or role ("third Claude account on the display"), never by name. Scan the outgoing diff for the bare names too, not just email domains.

- 2026-11-21: **Read quota from the endpoint the proxy spends against.** Google's primary and daily Antigravity endpoints report different quotas (49% vs 64% on one account); CPAMC routes through daily. Check the CPAMC log for the upstream host before trusting a quota endpoint.
- 2026-11-22: **A silent stop with no error in `aimon.log` means an outside kill.** Another project's subagent ran `Get-Process python* | Stop-Process -Force`, which matched `pythonw -m aimon`; the task's RestartCount does not cover outside kills. Find the culprit by searching agent transcripts for `Stop-Process|taskkill|pkill` at the last log timestamp (transcripts use UTC). `service.ps1 install` now adds a 5-minute watchdog trigger; the global rule (stop only your own PIDs) lives in `~/.agents/rules/testing-git-security.md`.
- When asked to clear quota staleness, verify the tile shows current quota. Treat a provider-confirmed zero with a future reset as a valid reading, and keep stale warnings for missing or expired evidence.
- 2026-12-19: **A reported reset deadline does not go stale.** Hiding cached accounts from `z` and the burn pile made the display show a later reset, and the owner missed resets. A percentage can age, but a future deadline stays true until it passes: always include it, and mark the row as cached instead of dropping it. Range-check a value only after the forcing that is meant to clamp it, and log every probe failure path so an account that silently becomes "cached" can be seen.
