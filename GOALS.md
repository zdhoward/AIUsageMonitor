# Accepted display decisions

## Owner answers (2026-12-01)

- No Google calls with agy's login: `antigravity_enabled` defaults to `false`, gating both the Console reader and the Proxy home's direct group, so Antigrav is absent from both pages. The T3 `antigravity` cache tile is always hidden. Reason: avoid another account suspension. Supersedes the 2026-11-29 and 2026-11-27 Antigrav display answers below while the switch is off.

## Owner answers (2026-11-29)

- Antigravity stays direct via T3 Code's active `agy` provider (never CPAMC). Keep one Antigravity provider active at a time in T3 and switch manually when quota runs out; the display automatically tracks whichever Antigravity instance is enabled (reading `antigravity-oauth-token` without OAuth refresh; both Proxy and Console show 5h and 7d).

## Owner answers (2026-11-27)

- Console Antigrav card stays as is (T3's stored Google login, 5h-only); Proxy home page remains the CPAMC source (O9 closed).
- Antigravity: one personal account in T3 only, read directly (not through CPAMC); no API key for now; the suspended account's appeal is pending (O13 closed).
- O4 closed (all four Claude accounts probe cleanly).

## Owner answers (2026-11-13)

- Versioning: patch fixes are pushed to `main` whenever they are ready, with no tag or GitHub release. Minor versions get a tag and a release.
- Proxy header `PROXY (n)` keeps counting accounts (T-033.2 closed). No next provider is planned (T-033.4 closed).
- Quota left in a window is usable: any amount above 0 shows at least 1%, and only a true 0 is a cooldown.
- Cooldown handling for the Flash (now labelled Neon, 2026-11-21) and Claude pools stays as it is; the owner sees no problem.
- README stays simple and user-facing.

## Proxy account sectors (2026-11-02)

- Keep provider totals and the earliest upcoming reset, and divide each pool's session and weekly rings into equal clockwise sectors for its active accounts. Preserve individual measurements, distinguish unknown from zero, and never infer a refill from a passed deadline. Account order is stable and anonymous; support older aggregate-only payloads.

## Idle delay (2026-10-27)

- Default-profile Console and Details wait 60 seconds before automatic saving, doubled from 30 seconds at the owner's request.

## Compact home (2026-10-26)

- Keep the existing three-row Console and add a profile/Studio Rows or Grid setting. Owner's Default uses Grid.
- Grid fits six cells (3x2 landscape) with Session/5h on the larger outer ring and Weekly inside, percentages and reset countdowns. The outer ring gives the short window more detail (owner refinement).
- Landscape cells are pinned once the named set exists: A top left, Codex top centre, Antigrav top right; B bottom left, bottom centre reserved and entirely empty, Argon bottom right. Portrait and unnamed setups keep the generic first-six service order.
- Antigravity (only when `antigravity_enabled` is true; off by default since 2026-12-01) shows Gemini quota from a direct read-only probe using T3's stored login. T3's `antigravity` cache entry is the Claude & GPT shared 3p allowance and is suppressed. Argon (`gemini-4-argon`) has no independent source in the current token, so it stays unknown with an honest reason rather than borrowing family/3p numbers.

## Due quota visibility (2026-10-25)

- Keep Console/Details awake, and leave an active automatic saver, whenever any reported quota window is due and its known usage is below 100% used. Unknown values and fully used quotas do not block saving. Delivered in v1.11.1; direct trigger acceptance remains pending.

## Profiles and wording (2026-10-25)

- **Wording:** the hardware is "the display" in the UI and user docs. "Device" is only for hardware/technical contexts (USB detection, reboot).
- **Profiles** (`profiles/`):
  - **Default:** Console → System → Parallax, no Details. The Console sleeps to the Companion face. System and Parallax never sleep. The Parallax playlist cycles the layered scenes (Miami Drive, Neon Skyline, Rainy Street), with random weather per scene turn: clear, rain, snow or storm.
  - **Dev:** every page and the original of every scene, with no screensaver.
  - **Dev (themes):** Console, Details, a theme-shift playlist and every theme-shift scene, with no screensaver.
- Only the Console page is required (it is the long-press home). Details is optional.
- **Pushing:** push completed work at milestones. Private repos need no confirmation; this repo is public, so anything newly public needs the owner's OK first.

## Automatic brightness (2026-10-24)

- Owner requested configurable daylight brightness and selected the owner's city. PC service fetches/caches SunriseSunset.io schedules; ESP applies PWM targets across every view without waking idle views.
- Installed defaults: day 255, night 40, startup fallback 80, 60-minute centred sunrise/sunset transitions and 1000ms device interpolation. Settings and failure behavior: [brightness guide](docs/BRIGHTNESS.md). Physical comfort and broader acceptance remain pending.

## Current display state (2026-10-23)

- The Console and Details dashboards remain the quota views. Companion and Images are optional additional views; Screensaver is automatic presentation and is not a navigation stop.
- Console and Details default to separate 30-second idle timers and wake on measured usage changes. Each has build-time enable, timeout and wake settings. Companion/Images never sleep. See [UI](docs/UI.md) and [Screensaver acceptance](docs/SCREENSAVER.md).
- T-010 default idle/wake behavior is built and flashed with framebuffer evidence. Sprint-end tests and broader touch/configuration/renderer acceptance remain pending. No new release tag is implied.

Final user choices from 2026-10-22; these supersede earlier portrait/bar/extra-page concepts.

- Default landscape (rotation 1), attached beneath a monitor and read at a glance.
- Exactly two views toggled by tapping: clean console and original details.
- Three stable providers: Claude A, Claude B, Codex.
- Two rings per provider: Session left, Weekly right. Show quota remaining, preserve window identity, keep weekly yellow and session capacity colors.
- Shared Session/Weekly column headers. Group `AI USAGE (3 CLIENTS)` on the left. Ring captions show large, bright reset countdowns; rings sit higher to make room.
- Keep the area under provider titles empty until the user requests content there. T3 is available for detailed information.
- Keep last known values bright during stale/missing data, while visibly reporting freshness. Unknown differs from zero; a reset deadline does not imply a refill.
- Keep animation restrained and the renderer easy for a future Claude pass to modify.
- Practical verification: build, run, inspect the display. Avoid expanding the test suite for visual refinements.

## Public project decisions

- MIT license, selected 2026-10-22. Documentation and framebuffer published to the public GitHub portfolio repository on 2026-10-22 at the user's direction.
- README uses the actual current dashboard framebuffer as the portfolio image. Document implemented pinout, reproducible setup and verified limitations.

## MINT decisions (2026-10-23)

- Use Grobot as the practical starting engine; keep the adapter thin and replaceable. Prioritize simplicity, smooth movement and table-driven emotion growth.
- Companion displays facial features across the full canvas: eyes, mouth and occasional effects; no permanent body or enclosure.
- PC service owns mood, reaction priority and optional CPU/RAM awareness; firmware owns smooth rendering and safe state expiry. Preserve the existing sole serial owner.
- See [MINT](docs/MINT.md) and [T-009](.tickets/T-009.md) for implementation and remaining validation.

Historical board/local-machine identifiers remain in earlier commits and are disclosed in the release record. Source/configuration are authoritative for implementation values; [docs/UI.md](docs/UI.md) explains the renderer.
