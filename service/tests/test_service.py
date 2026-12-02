"""Run: cd service && python -m unittest -v"""

from __future__ import annotations

import json
import sqlite3
import tempfile
import time
import unittest
from pathlib import Path
from unittest import mock

from aimon.config import Settings
from aimon.models import Account, Activity, UsageRecord, Window
from aimon.pricing import Pricing
from aimon import quota_history, snapshot
from aimon.snapshot import Collector, State, build_payload, select_accounts, short_model
from aimon.sources import antigravity, cpamc, opencode_db, openrouter, t3_activity, t3_limits
from aimon.sources.session_logs import SessionLogScanner

NOW = 1_792_600_000.0  # fixed clock
PRICING = Pricing({"m-priced": {"input_cost_per_token": 1e-6, "output_cost_per_token": 1e-5, "cache_read_input_token_cost": 1e-7}})


def iso(ts: float) -> str:
    return time.strftime("%Y-%m-%dT%H:%M:%S.000Z", time.gmtime(ts))


class T3LimitsTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.home = Path(self.tmp.name)
        (self.home / "caches").mkdir()
        (self.home / "userdata").mkdir()
        (self.home / "userdata" / "settings.json").write_text(
            # Every cache a test writes needs a registered instance: orphaned caches are skipped.
            json.dumps({"providerInstances": {"claudeAgent": {"displayName": "CL1"}, "a": {}, "b": {}, "codex": {}}}),
            encoding="utf-8",
        )

    def tearDown(self):
        self.tmp.cleanup()

    def write(self, name, doc):
        (self.home / "caches" / name).write_text(doc if isinstance(doc, str) else json.dumps(doc), encoding="utf-8")

    def test_reads_windows_and_hides_email(self):
        self.write(
            "claudeAgent.json",
            {
                "driver": "claudeAgent",
                "instanceId": "claudeAgent",
                "enabled": True,
                "accentColor": "#eb4325",
                "auth": {"status": "authenticated", "email": "secret@example.com", "label": "Claude Pro Subscription"},
                "usageLimits": {
                    "checkedAt": iso(NOW - 60),
                    "windows": [
                        {"id": "five_hour", "kind": "session", "windowDurationMins": 300, "usedPercent": 37, "resetsAt": iso(NOW + 3600)},
                        {"id": "seven_day", "kind": "weekly", "windowDurationMins": 10080, "usedPercent": 91, "resetsAt": iso(NOW + 86400)},
                    ],
                },
            },
        )
        [acct] = t3_limits.read_accounts(self.home)
        self.assertEqual(acct.name, "CL1")
        self.assertEqual(acct.plan, "Pro")
        self.assertEqual(acct.color, "eb4325")
        self.assertEqual([w.label for w in acct.windows], ["5h", "7d"])
        self.assertEqual(acct.windows[1].used_percent, 91)
        self.assertNotIn("secret", json.dumps(acct.__dict__, default=str))

    def test_reset_credits(self):
        base = {"driver": "claudeAgent", "enabled": True, "usageLimits": {"checkedAt": iso(NOW), "windows": []}}
        self.write("a.json", {**base, "instanceId": "a", "usageLimits": {**base["usageLimits"], "resetCredits": {"availableCount": 2}}})
        self.write("b.json", {**base, "instanceId": "b"})
        by_id = {a.instance_id: a for a in t3_limits.read_accounts(self.home)}
        self.assertEqual(by_id["a"].reset_credits, 2)
        self.assertIsNone(by_id["b"].reset_credits)

    def test_malformed_and_irrelevant_caches_are_skipped(self):
        self.write("broken.json", "{not json")
        self.write("grok.json", {"driver": "grok", "enabled": True})
        self.assertEqual(t3_limits.read_accounts(self.home), [])

    def test_missing_limits_is_unavailable_not_zero(self):
        self.write("codex.json", {"driver": "codex", "enabled": True, "auth": {"status": "unauthenticated"}})
        [acct] = t3_limits.read_accounts(self.home)
        self.assertEqual(acct.windows, [])
        self.assertEqual(acct.unavailable, "signed out")

    def test_unsupported_reason_is_kept(self):
        self.write("codex.json", {"driver": "codex", "enabled": True, "usageLimits": {"checkedAt": iso(NOW), "windows": [], "unavailable": {"reason": "unsupported"}}})
        [acct] = t3_limits.read_accounts(self.home)
        self.assertEqual(acct.unavailable, "unsupported")


class AntigravityTests(unittest.TestCase):
    """Retained fixtures for the direct Gemini quota reader (not executed in this lane)."""

    def models(self):
        return {
            "gemini-2.5-pro": {
                "modelProvider": "MODEL_PROVIDER_GOOGLE",
                "quotaInfo": {"remainingFraction": 0.75, "resetTime": iso(NOW + 3600)},
                "weeklyQuotaInfo": {"remainingFraction": 0.5, "resetTime": iso(NOW + 86400)},
            },
            "gemini-3-flash": {
                "modelProvider": "MODEL_PROVIDER_GOOGLE",
                "quotaInfo": {"remainingFraction": 0.9, "resetTime": iso(NOW + 7200)},
            },
            "claude-opus-5-5-high": {
                "modelProvider": "MODEL_PROVIDER_ANTHROPIC",
                "quotaInfo": {"remainingFraction": 0.0, "resetTime": iso(NOW + 3600)},
            },
        }

    def test_fraction_is_remaining_and_aggregates_gemini_only(self):
        self.assertAlmostEqual(antigravity.fraction_to_used(0.92816395), 7.183605, places=4)
        self.assertEqual(antigravity.fraction_to_used(1), 0)
        self.assertEqual(antigravity.fraction_to_used(0), 100)
        self.assertEqual(antigravity.fraction_to_used(-0.5), 100)  # clamped, never negative
        self.assertEqual(antigravity.fraction_to_used(1.5), 0)
        for bad in (None, True, "0.5", float("nan")):
            self.assertIsNone(antigravity.fraction_to_used(bad))

        accounts = antigravity.accounts_from_models(self.models(), NOW)
        self.assertEqual(len(accounts), 1)
        antigrav = accounts[0]
        self.assertEqual(antigrav.name, "Antigrav")
        self.assertEqual([(w.label, round(w.used_percent, 1)) for w in antigrav.windows],
                         [("5h", 25.0), ("7d", 50.0)])
        self.assertEqual(antigrav.checked_at, NOW)
        # Claude's exhausted model must never become the Gemini number.
        self.assertNotIn(100.0, [w.used_percent for w in antigrav.windows])

    def test_argon_quota_does_not_replace_gemini_allowance(self):
        models = self.models()
        models[antigravity.ARGON_MODEL] = {
            "modelProvider": "MODEL_PROVIDER_GOOGLE",
            "quotaInfo": {"remainingFraction": 0.0, "resetTime": iso(NOW + 3600)},
        }
        accounts = antigravity.accounts_from_models(models, NOW)
        self.assertEqual([a.name for a in accounts], ["Antigrav"])
        self.assertEqual(accounts[0].windows[0].used_percent, 25.0)

    def test_optional_weekly_is_never_invented(self):
        doc = {"gemini-3-flash": self.models()["gemini-3-flash"]}
        (antigrav,) = antigravity.accounts_from_models(doc, NOW)
        self.assertEqual([w.label for w in antigrav.windows], ["5h"])
        self.assertIsNotNone(antigrav.windows[0].resets_at)

    def test_malformed_data_is_bounded_and_unavailable(self):
        with self.assertRaises(antigravity.QuotaError):
            antigravity.accounts_from_models(["not", "a", "map"], NOW)
        (antigrav,) = antigravity.accounts_from_models(
            {"gemini-3-flash": "junk", "gemini-2.5-pro": {"quotaInfo": {"remainingFraction": "x"}}}, NOW
        )
        self.assertEqual(antigrav.windows, [])
        self.assertEqual(antigrav.unavailable, "no Gemini quota")

    def buckets(self):
        return [
            {"bucketId": "gemini-weekly", "remainingFraction": 0.178, "resetTime": iso(NOW + 97 * 3600)},
            {"bucketId": "gemini-5h", "resetTime": iso(NOW + 4900)},  # absent fraction = exhausted
            {"bucketId": "3p-weekly", "remainingFraction": 0, "resetTime": iso(NOW + 1100)},
            {"bucketId": "3p-5h", "remainingFraction": 1, "disabled": True},
            {"bucketId": "gemini-argon-wtu-weekly", "remainingFraction": 0.5, "resetTime": iso(NOW + 94 * 3600)},
        ]

    def test_summary_supplies_gemini_weekly_and_ignores_argon(self):
        accounts = antigravity.accounts_from_models(self.models(), NOW)
        updated = antigravity.apply_summary(accounts, self.buckets(), NOW)
        self.assertEqual([a.name for a in updated], ["Antigrav"])
        antigrav = updated[0]
        self.assertEqual([(w.label, round(w.used_percent, 1)) for w in antigrav.windows],
                         [("5h", 100.0), ("7d", 82.2)])
        self.assertAlmostEqual(antigrav.windows[1].resets_at - NOW, 97 * 3600, delta=1)
        # The Claude/GPT 3p and legacy Argon buckets never leak into Gemini.
        self.assertEqual(len(antigrav.windows), 2)

    def test_summary_without_matching_buckets_keeps_model_data(self):
        accounts = antigravity.accounts_from_models(self.models(), NOW)
        (antigrav,) = antigravity.apply_summary(accounts, [{"bucketId": "3p-weekly", "remainingFraction": 0}], NOW)
        self.assertEqual([(w.label, round(w.used_percent, 1)) for w in antigrav.windows],
                         [("5h", 25.0), ("7d", 50.0)])

    def test_summary_failure_falls_back_to_models(self):
        with tempfile.TemporaryDirectory() as d:
            reader = antigravity.AntigravityReader(Path(d), refresh_s=300, timeout_s=1)
            token = antigravity.Token("i", "s", "r", "p")
            with mock.patch.object(antigravity, "discover_token", return_value=antigravity.TokenChoice(token, "p", None)), \
                 mock.patch.object(antigravity, "refresh_access_token", return_value=("a", NOW + 3600)), \
                 mock.patch.object(antigravity, "fetch_models", return_value=self.models()), \
                 mock.patch.object(antigravity, "fetch_quota_summary", side_effect=antigravity.QuotaError("http 500")):
                antigrav = next(a for a in reader.read(NOW) if a.name == "Antigrav")
            self.assertEqual([w.label for w in antigrav.windows], ["5h", "7d"])

    def test_failed_refresh_retains_last_good_checked_at(self):
        with tempfile.TemporaryDirectory() as d:
            reader = antigravity.AntigravityReader(Path(d), refresh_s=300, timeout_s=1)
            good = antigravity.accounts_from_models(self.models(), NOW - 600)
            reader._good = good
            reader._next = 0.0
            with mock.patch.object(antigravity, "discover_token",
                                   return_value=antigravity.TokenChoice(None, None, "no stored login")):
                accounts = reader.read(NOW)
            antigrav = next(a for a in accounts if a.name == "Antigrav")
            self.assertEqual(antigrav.checked_at, NOW - 600)  # original, not refreshed
            self.assertEqual([w.label for w in antigrav.windows], ["5h", "7d"])
            self.assertEqual(reader._next, NOW + 300)  # failure also waits the cadence

    def test_success_is_cached_for_the_cadence(self):
        with tempfile.TemporaryDirectory() as d:
            reader = antigravity.AntigravityReader(Path(d), refresh_s=300, timeout_s=1)
            reader._good = antigravity.accounts_from_models(self.models(), NOW)
            reader._next = NOW + 300
            with mock.patch.object(antigravity, "_post_json", side_effect=AssertionError("must not poll")):
                accounts = reader.read(NOW + 10)
            self.assertEqual(next(a for a in accounts if a.name == "Antigrav").checked_at, NOW)

    def _write_settings(self, home: Path, instances: dict) -> None:
        (home / "userdata").mkdir(parents=True, exist_ok=True)
        (home / "userdata" / "settings.json").write_text(
            json.dumps({"providerInstances": instances}), encoding="utf-8"
        )

    def _write_oauth(self, home: Path, profile: str, access_token: str, expiry: str) -> None:
        acp = home / "userdata" / "providers" / "antigravity" / profile / "antigravity-acp"
        acp.mkdir(parents=True, exist_ok=True)
        (acp / "antigravity-oauth-token").write_text(
            json.dumps({
                "auth_method": "consumer",
                "id_token_email": "private-example@example.invalid",
                "token": {
                    "access_token": access_token,
                    "token_type": "Bearer",
                    "refresh_token": "secret-refresh-token",
                    "expiry": expiry,
                },
            }),
            encoding="utf-8",
        )

    def _write_legacy(self, home: Path, profile: str, refresh_token: str, project_id: str) -> None:
        acp = home / "userdata" / "providers" / "antigravity" / profile / "antigravity-acp"
        acp.mkdir(parents=True, exist_ok=True)
        (acp / "acp_token.json").write_text(
            json.dumps({
                "client_id": "cid",
                "client_secret": "csec",
                "refresh_token": refresh_token,
                "project_id": project_id,
            }),
            encoding="utf-8",
        )

    def test_discover_token_picks_enabled_hashed_oauth_profile_over_disabled_legacy(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            self._write_settings(home, {
                "antigravity": {"driver": "antigravity", "enabled": False},
                "antigravity_2": {"driver": "antigravity", "enabled": True},
            })
            old_dir = antigravity.profile_dir_key("antigravity")
            new_dir = antigravity.profile_dir_key("antigravity_2")
            self._write_legacy(home, old_dir, "old-refresh", "old-proj")
            self._write_oauth(home, old_dir, "old-access", "2026-11-29T15:00:00.1234567-05:00")
            self._write_oauth(home, new_dir, "new-access", "2026-11-29T16:00:00.7654321-05:00")

            choice = antigravity.discover_token(home)
            self.assertEqual(choice.profile, new_dir)
            self.assertIsNone(choice.reason)
            assert choice.token is not None
            self.assertEqual(choice.token.access_token, "new-access")
            self.assertFalse(choice.token.can_refresh)
            self.assertIsNotNone(choice.token.access_expires)
            self.assertNotIn("private-example", str(choice))
            self.assertNotIn("secret-refresh-token", str(choice))

    def test_discover_token_prefers_oauth_token_over_legacy_in_same_profile(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            self._write_settings(home, {"antigravity": {"driver": "antigravity", "enabled": True}})
            prof = antigravity.profile_dir_key("antigravity")
            self._write_legacy(home, prof, "legacy-refresh", "proj")
            self._write_oauth(home, prof, "fresh-oauth-access", iso(NOW + 3600))

            choice = antigravity.discover_token(home)
            self.assertEqual(choice.profile, prof)
            assert choice.token is not None
            self.assertEqual(choice.token.access_token, "fresh-oauth-access")
            self.assertFalse(choice.token.can_refresh)

    def test_discover_token_returns_disabled_when_all_instances_disabled(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            self._write_settings(home, {
                "antigravity": {"driver": "antigravity", "enabled": False},
                "antigravity_2": {"driver": "antigravity", "enabled": False},
            })
            self._write_legacy(home, antigravity.profile_dir_key("antigravity"), "legacy-refresh", "proj")
            self._write_oauth(home, antigravity.profile_dir_key("antigravity_2"), "oauth-access", iso(NOW + 3600))

            choice = antigravity.discover_token(home)
            self.assertIsNone(choice.token)
            self.assertIsNone(choice.profile)
            self.assertEqual(choice.reason, antigravity.DISABLED_REASON)

    def test_reader_switches_immediately_hides_when_disabled_and_recovers_on_refresh(self):
        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            p1 = antigravity.profile_dir_key("antigravity")
            p2 = antigravity.profile_dir_key("antigravity_2")
            self._write_settings(home, {
                "antigravity": {"driver": "antigravity", "enabled": True},
                "antigravity_2": {"driver": "antigravity", "enabled": False},
            })
            self._write_oauth(home, p1, "tok-1", iso(NOW + 120))
            self._write_oauth(home, p2, "tok-2", iso(NOW + 3600))

            reader = antigravity.AntigravityReader(home, refresh_s=300, timeout_s=1)
            models_a = {"gemini-4-neon": {"modelProvider": "MODEL_PROVIDER_GOOGLE", "quotaInfo": {"remainingFraction": 0.9}}}
            models_b = {"gemini-4-neon": {"modelProvider": "MODEL_PROVIDER_GOOGLE", "quotaInfo": {"remainingFraction": 0.4}}}
            seen_tokens: list[str] = []

            def fake_models(_token, access, _timeout):
                seen_tokens.append(access)
                return models_a if access.startswith("tok-1") else models_b

            with mock.patch.object(antigravity, "refresh_access_token", side_effect=AssertionError("must not refresh")), \
                 mock.patch.object(antigravity, "fetch_models", side_effect=fake_models), \
                 mock.patch.object(antigravity, "fetch_quota_summary", side_effect=antigravity.QuotaError("skip")):
                # Initial read of active profile 1
                a1 = reader.read(NOW)
                self.assertEqual(round(a1[0].windows[0].used_percent, 1), 10.0)
                self.assertEqual(seen_tokens, ["tok-1"])

                # Switch enabled provider to profile 2 -> switches immediately within cadence
                self._write_settings(home, {
                    "antigravity": {"driver": "antigravity", "enabled": False},
                    "antigravity_2": {"driver": "antigravity", "enabled": True},
                })
                a2 = reader.read(NOW + 5)
                self.assertEqual(round(a2[0].windows[0].used_percent, 1), 60.0)
                self.assertEqual(seen_tokens, ["tok-1", "tok-2"])

                # Disable all Antigravity instances -> returns []
                self._write_settings(home, {
                    "antigravity": {"driver": "antigravity", "enabled": False},
                    "antigravity_2": {"driver": "antigravity", "enabled": False},
                })
                self.assertEqual(reader.read(NOW + 10), [])

                # Re-enable profile 1 with an already-expired oauth token -> placeholder, no refresh call
                self._write_settings(home, {
                    "antigravity": {"driver": "antigravity", "enabled": True},
                    "antigravity_2": {"driver": "antigravity", "enabled": False},
                })
                expired = reader.read(NOW + 200)
                self.assertEqual(expired[0].unavailable, antigravity.EXPIRED_REASON)
                self.assertEqual(seen_tokens, ["tok-1", "tok-2"])

                # When agy refreshes the oauth token on disk, recover immediately on next read
                self._write_oauth(home, p1, "tok-1-fresh", iso(NOW + 3800))
                recovered = reader.read(NOW + 205)
                self.assertIsNone(recovered[0].unavailable)
                self.assertEqual(round(recovered[0].windows[0].used_percent, 1), 10.0)
                self.assertEqual(seen_tokens, ["tok-1", "tok-2", "tok-1-fresh"])

                # Once valid, expired token after cadence keeps last-good checked_at without refresh_access_token
                self._write_oauth(home, p1, "tok-1-expired", iso(NOW + 400))
                stale = reader.read(NOW + 506)
                self.assertEqual(stale[0].checked_at, NOW + 205)
                self.assertEqual(round(stale[0].windows[0].used_percent, 1), 10.0)


class AccountSelectionTests(unittest.TestCase):
    def test_cap_keeps_pinned_providers_over_duplicate_caches(self):
        def acct(iid, name, driver):
            return Account(iid, name, driver, None, "888888")

        accounts = [
            acct("claudeAgent", "A", "claudeAgent"),
            acct("claudeAgent_claude_2", "B", "claudeAgent"),
            acct("codex", "Codex", "codex"),
            acct("codex_dup", "Codex 2", "codex"),
            acct("antigravity_direct", "Antigrav", "antigravity"),
            acct("openrouter", "OpenRouter", "openrouter"),
            acct("cursor", "Cursor", "cursor"),
        ]
        kept = [a.name for a in select_accounts(accounts)]
        self.assertLessEqual(len(kept), 6)
        self.assertEqual(set(kept), {"A", "B", "Codex", "Codex 2", "Antigrav", "OpenRouter"})


class TranscriptTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.root = Path(self.tmp.name)

    def tearDown(self):
        self.tmp.cleanup()

    def test_claude_dedupes_message_blocks_and_reads_appends_incrementally(self):
        f = self.root / "p" / "s.jsonl"
        f.parent.mkdir()
        line = lambda mid, out: json.dumps(
            {"type": "assistant", "timestamp": iso(time.time()), "requestId": "r" + mid,
             "message": {"id": mid, "model": "m-priced", "usage": {"input_tokens": 5, "cache_read_input_tokens": 100, "cache_creation_input_tokens": 10, "output_tokens": out}}}
        ) + "\n"
        f.write_text(line("a", 1) + line("a", 7) + json.dumps({"type": "user"}) + "\n", encoding="utf-8")
        sc = SessionLogScanner(self.root, "claudeAgent", "claude", 7)
        sc.refresh()
        recs = list(sc.records().values())
        self.assertEqual(len(recs), 1)
        self.assertEqual(recs[0].out, 7)
        with f.open("a", encoding="utf-8") as fh:
            fh.write(line("b", 3))
            fh.write('{"type": "assistant", "partial')  # incomplete line must wait
        sc.refresh()
        self.assertEqual(len(sc.records()), 2)

    def test_codex_token_counts_model_and_rate_limits(self):
        f = self.root / "rollout.jsonl"
        tc = lambda total, last, rl=None: json.dumps(
            {"timestamp": iso(time.time()), "type": "event_msg",
             "payload": {"type": "token_count", "info": {"total_token_usage": {"t": total}, "last_token_usage": last}, **({"rate_limits": rl} if rl else {})}}
        ) + "\n"
        rl = {"primary": {"used_percent": 12.0, "window_minutes": 300, "resets_at": NOW + 100}, "secondary": {"used_percent": 4.0, "window_minutes": 10080, "resets_at": NOW + 9000}}
        f.write_text(
            json.dumps({"timestamp": iso(time.time()), "type": "turn_context", "payload": {"model": "gpt-x"}}) + "\n"
            + tc(10, {"input_tokens": 100, "cached_input_tokens": 60, "output_tokens": 9}, rl)
            + tc(10, {"input_tokens": 100, "cached_input_tokens": 60, "output_tokens": 9}),  # repeat, no new tokens
            encoding="utf-8",
        )
        sc = SessionLogScanner(self.root, "codex", "codex", 7)
        sc.refresh()
        [rec] = sc.records().values()
        self.assertEqual((rec.model, rec.uncached_in, rec.cache_read, rec.out), ("gpt-x", 40, 60, 9))
        ts, payload = sc.latest_rate_limits()
        self.assertEqual(payload["primary"]["used_percent"], 12.0)

    def test_truncated_file_is_rescanned(self):
        f = self.root / "s.jsonl"
        rec = json.dumps({"type": "assistant", "timestamp": iso(time.time()), "requestId": "r", "message": {"id": "x", "model": "m", "usage": {"output_tokens": 1}}}) + "\n"
        f.write_text(rec * 3, encoding="utf-8")
        sc = SessionLogScanner(self.root, "a", "claude", 7)
        sc.refresh()
        f.write_text("", encoding="utf-8")
        sc.refresh()
        self.assertEqual(len(sc.records()), 0)


class ActivityTests(unittest.TestCase):
    def test_running_beats_idle_and_old_runs_are_ignored(self):
        rows = [
            ("claudeAgent_claude_2", "running", iso(NOW - 30), None, "claude-opus-5-5"),
            ("codex", "running", iso(NOW - 10 * 3600), None, "gpt"),  # stuck, ignored
            ("claudeAgent", "completed", iso(NOW - 600), iso(NOW - 500), "claude-sonnet-5-5"),
        ]
        a = t3_activity.activity_from_rows(rows, NOW, 6 * 3600)
        self.assertEqual((a.state, a.instance_id, a.running), ("running", "claudeAgent_claude_2", 1))

    def test_idle_reports_last_completed(self):
        rows = [("claudeAgent", "completed", iso(NOW - 600), iso(NOW - 500), "m")]
        a = t3_activity.activity_from_rows(rows, NOW, 3600)
        self.assertEqual((a.state, a.instance_id), ("idle", "claudeAgent"))
        self.assertAlmostEqual(a.since, NOW - 500, delta=1)


class OpenCodeTests(unittest.TestCase):
    def test_reads_v1_and_v2_tables(self):
        with tempfile.TemporaryDirectory() as d:
            db = Path(d) / "oc.db"
            con = sqlite3.connect(db)
            con.execute("create table message (id text, time_created int, data text)")
            con.execute("create table session_message (id text, type text, time_created int, data text)")
            ms = int(NOW * 1000)
            con.execute("insert into message values ('m1', ?, ?)", (ms, json.dumps({"role": "assistant", "providerID": "nvidia", "modelID": "z-ai/glm", "tokens": {"input": 5, "output": 2, "cache": {}}, "cost": 0})))
            con.execute("insert into session_message values ('m2','assistant', ?, ?)", (ms, json.dumps({"model": {"id": "deepseek-free", "providerID": "opencode"}, "tokens": {"input": 1, "output": 1, "reasoning": 1, "cache": {"read": 3}}, "cost": 0})))
            con.commit()
            con.close()
            recs = opencode_db.read_records(db, NOW - 10)
        self.assertEqual(sorted(r.account for r in recs), ["opencode:nvidia", "opencode:opencode"])
        self.assertTrue(all(opencode_db.is_free(r, []) for r in recs))

    def test_missing_db_is_empty(self):
        self.assertEqual(opencode_db.read_records(Path("Z:/nope/oc.db"), 0), [])


class OpenRouterTests(unittest.TestCase):
    def test_parse(self):
        st = openrouter.parse({"free_model_daily_requests": {"used": 3, "limit": 50}, "usage_daily": 0.25, "effective_budget": {"remaining_usd": 0.75}, "is_free_tier": True}, NOW)
        self.assertEqual((st.free_used, st.free_limit, st.usd_daily, st.budget_remaining), (3, 50, 0.25, 0.75))


class PayloadTests(unittest.TestCase):
    def settings(self):
        return Settings()

    def state(self, **kw):
        acct = Account("claudeAgent", "CL1", "claudeAgent", "Pro", "eb4325", [
            Window("five_hour", "session", "5h", 37, NOW + 3600, 300),
            Window("seven_day", "weekly", "7d", 91, NOW + 86400, 10080),
        ], checked_at=NOW - 60)
        base = dict(accounts=[acct], activity=Activity("running", "claudeAgent", "claude-opus-5-5", 1, NOW - 20))
        base.update(kw)
        return State(**base)

    def test_shape_and_pressure(self):
        p = build_payload(self.state(), NOW, PRICING, self.settings(), 7)
        self.assertEqual(p["v"], 1)
        self.assertEqual(p["hi"], {"u": 91, "p": "CL1", "w": "7d"})
        self.assertEqual(p["act"], {"s": "run", "p": "CL1", "m": "opus-5-5", "t": 20})
        self.assertEqual(p["acc"][0]["w"][0], {"l": "5h", "u": 37, "r": 3600})
        self.assertLess(len(json.dumps(p, separators=(",", ":"))), 2048)

    def test_reset_credits_sent_including_zero(self):
        st = self.state()
        self.assertNotIn("rc", build_payload(st, NOW, PRICING, self.settings())["acc"][0])
        st.accounts[0].reset_credits = 0
        self.assertEqual(build_payload(st, NOW, PRICING, self.settings())["acc"][0]["rc"], 0)
        st.accounts[0].reset_credits = 1
        self.assertEqual(build_payload(st, NOW, PRICING, self.settings())["acc"][0]["rc"], 1)

    def test_expired_window_retains_last_measured_usage(self):
        st = self.state()
        st.accounts[0].windows[0].resets_at = NOW - 5
        p = build_payload(st, NOW, PRICING, self.settings())
        self.assertEqual(p["acc"][0]["w"][0], {"l": "5h", "u": 37, "r": 0})

    def test_unreported_percent_is_minus_one(self):
        st = self.state()
        st.accounts[0].windows[0].used_percent = None
        p = build_payload(st, NOW, PRICING, self.settings())
        self.assertEqual(p["acc"][0]["w"][0]["u"], -1)

    def test_stale_accounts_flagged_and_excluded_from_pressure(self):
        st = self.state()
        st.accounts[0].checked_at = NOW - 3 * 3600
        p = build_payload(st, NOW, PRICING, self.settings())
        self.assertEqual(p["acc"][0]["st"], 1)
        self.assertNotIn("hi", p)

    def test_costs_tokens_and_unpriced(self):
        recs = [
            UsageRecord(NOW - 60, "claudeAgent", "m-priced", 1000, 10000, 0, 100),
            UsageRecord(NOW - 60, "claudeAgent", "m-unknown", 50, 0, 0, 5),
        ]
        p = build_payload(self.state(records=recs), NOW, PRICING, self.settings())
        # 1000*1e-6 + 10000*1e-7 + 100*1e-5 = 0.003 USD -> 0 cents (rounded); tokens still counted
        self.assertEqual(p["use"]["o1"], 105)
        self.assertEqual(p["use"]["unp"], 1)
        self.assertEqual(len(p["use"]["h"]), 24)

    def test_source_errors_and_openrouter_errors_are_reported(self):
        st = self.state(errors={"t3_limits": "OSError"}, openrouter=openrouter.OpenRouterStatus(NOW - 5, error="offline"))
        p = build_payload(st, NOW, PRICING, self.settings())
        self.assertEqual(p["ok"], 0)
        self.assertEqual(p["err"], "t3_limits")
        self.assertEqual(p["or"], {"x": "offline", "age": 5})

    def test_no_data_at_all(self):
        p = build_payload(State(), NOW, PRICING, self.settings())
        self.assertEqual(p["act"], {"s": "na"})
        self.assertEqual(p["acc"], [])
        self.assertNotIn("hi", p)
        self.assertEqual(p["or"], {"x": "pending"})

    def test_short_model(self):
        self.assertEqual(short_model("claude-opus-5-5"), "opus-5-5")
        self.assertEqual(short_model("openrouter/google/gemma:free"), "gemma")


class RefreshCadenceTests(unittest.TestCase):
    """Retained regression cases for the split refresh (not executed in this lane)."""

    def make_collector(self, tmp: Path):
        settings = Settings(
            t3_home=tmp,
            log_dir=tmp / "logs",
            antigravity_enabled=False,
            openrouter_enabled=False,
            serial_enabled=False,
        )
        with mock.patch.object(snapshot, "discover_transcript_roots", return_value=[]):
            return Collector(settings)

    def test_lightweight_pass_skips_heavy_aggregation(self):
        account = Account("codex", "Codex", "codex", "Plus", "888888",
                          [Window("primary", "session", "5h", 12, NOW + 3600, 300)], checked_at=NOW - 60)
        records = [UsageRecord(NOW - 60, "codex", "m-priced", 10, 0, 0, 5)]
        with tempfile.TemporaryDirectory() as d:
            collector = self.make_collector(Path(d))
            collector.state = State(accounts=[account], records=records,
                                    free_records=records, activity=Activity("idle", "codex"))
            with mock.patch.object(t3_limits, "read_accounts", return_value=[account]), \
                 mock.patch.object(t3_activity, "read_activity", return_value=Activity("idle", "codex")), \
                 mock.patch.object(opencode_db, "read_records") as read_records, \
                 mock.patch.object(openrouter, "fetch") as fetch:
                read_records.return_value = []
                st = collector.refresh(NOW + 2, heavy=False)
                read_records.assert_not_called()
                fetch.assert_not_called()
                # Heavy metrics are carried over untouched between light passes.
                self.assertIs(st.records, records)
                self.assertIs(st.free_records, records)
                self.assertEqual(st.activity.state, "idle")

                collector.refresh(NOW + 10, heavy=True)
                read_records.assert_called_once()  # first heavy pass runs the source
                collector.refresh(NOW + 20, heavy=True)
                read_records.assert_called_once()  # its own 30 s cadence has not elapsed
                collector.refresh(NOW + 45, heavy=True)
                self.assertEqual(read_records.call_count, 2)

    def test_antigravity_cache_tile_hidden_when_probe_off(self):
        agy = Account("antigravity_2", "Agy", "antigravity", "Google", None, [])
        codex = Account("codex", "Codex", "codex", "Plus", "888888",
                        [Window("primary", "session", "5h", 12, NOW + 3600, 300)], checked_at=NOW - 60)
        with tempfile.TemporaryDirectory() as d:
            collector = self.make_collector(Path(d))  # antigravity_enabled=False
            with mock.patch.object(t3_limits, "read_accounts", return_value=[agy, codex]), \
                 mock.patch.object(t3_activity, "read_activity", return_value=Activity("idle", "codex")), \
                 mock.patch.object(opencode_db, "read_records", return_value=[]):
                st = collector.refresh(NOW, heavy=False)
        self.assertEqual([a.driver for a in st.accounts], ["codex"])

    def test_codex_merge_publishes_fresh_account_copies(self):
        published = Account("codex", "Codex", "codex", "Plus", "888888",
                            [Window("primary", "session", "5h", 40, NOW + 600, 300)], checked_at=NOW - 120)
        rate_limits = {"primary": {"used_percent": 12.0, "window_minutes": 300, "resets_at": NOW + 900}}
        scanner = mock.Mock(flavor="codex", account="codex")
        scanner.latest_rate_limits.return_value = (NOW - 30, rate_limits)
        with tempfile.TemporaryDirectory() as d:
            collector = self.make_collector(Path(d))
            collector.scanners = [scanner]
            collector.state = State(accounts=[published], activity=Activity("idle", "codex"))
            with mock.patch.object(t3_limits, "read_accounts", return_value=[published]), \
                 mock.patch.object(t3_activity, "read_activity", return_value=Activity("idle", "codex")):
                st = collector.refresh(NOW, heavy=False)
        merged = st.accounts[0]
        self.assertIsNot(merged, published)
        self.assertEqual(merged.checked_at, NOW - 30)
        self.assertEqual(merged.source, "codex_log")
        # The previously published object keeps its own values.
        self.assertEqual(published.checked_at, NOW - 120)
        self.assertEqual(published.windows[0].used_percent, 40)


class QuotaHistoryTests(unittest.TestCase):
    def make(self, d: str) -> quota_history.QuotaHistory:
        return quota_history.QuotaHistory(Path(d) / "logs" / "quota_history.jsonl", max_entries=20)

    @staticmethod
    def acct(used, resets_at, checked_at=NOW):
        return Account("claudeAgent", "CL1", "claudeAgent", "Pro", "eb4325",
                       [Window("five_hour", "session", "5h", used, resets_at, 300)], checked_at=checked_at)

    def entries(self, history) -> list[dict]:
        return [json.loads(line) for line in history.path.read_text(encoding="utf-8").splitlines()]

    def test_unchanged_reads_and_check_times_stay_silent(self):
        with tempfile.TemporaryDirectory() as d:
            history = self.make(d)
            self.assertEqual(history.observe([self.acct(20, NOW + 3600)], NOW), [])
            history.observe([self.acct(20, NOW + 3600, checked_at=NOW + 60)], NOW + 60)
            self.assertFalse(history.path.exists())

    def test_drop_before_old_deadline_is_unexpected(self):
        with tempfile.TemporaryDirectory() as d:
            history = self.make(d)
            history.observe([self.acct(40, NOW + 3600)], NOW)
            written = history.observe([self.acct(10, NOW + 3600)], NOW + 5)
            self.assertEqual(len(written), 1)
            self.assertEqual(written[0]["x"], quota_history.UNEXPECTED)
            [entry] = self.entries(history)
            # Identity only: no display name, path or credential reaches the log.
            self.assertEqual((entry["i"], entry["s"], entry["w"], entry["u"]), ("claudeAgent", "t3_cache", "five_hour", 10.0))
            self.assertNotIn("CL1", json.dumps(entry))

    def test_drop_after_deadline_is_not_flagged(self):
        with tempfile.TemporaryDirectory() as d:
            history = self.make(d)
            history.observe([self.acct(40, NOW + 60)], NOW)
            written = history.observe([self.acct(0, NOW + 6 * 3600)], NOW + 120)
            self.assertEqual(len(written), 1)
            self.assertNotIn("x", written[0])

    def test_file_stays_within_its_entry_bound(self):
        with tempfile.TemporaryDirectory() as d:
            history = self.make(d)
            for step in range(30):
                history.observe([self.acct(step % 90, NOW + 6 * 3600)], NOW + step)
            lines = history.path.read_text(encoding="utf-8").splitlines()
            self.assertLessEqual(len(lines), 20)
            self.assertTrue(history.backup.exists())


class WarningPayloadTests(unittest.TestCase):
    def state(self):
        return State(accounts=[Account("claudeAgent", "CL1", "claudeAgent", "Pro", "eb4325", [
            Window("five_hour", "session", "5h", 37, NOW + 3600, 300),
            Window("seven_day", "weekly", "7d", 91, NOW + 86400, 10080),
        ], checked_at=NOW - 60)])

    def test_warning_interval_defaults_and_bounds(self):
        self.assertEqual(build_payload(self.state(), NOW, PRICING, Settings())["warn"], 3600)
        self.assertEqual(build_payload(self.state(), NOW, PRICING, Settings(reset_warning_s=0))["warn"], 0)
        self.assertEqual(build_payload(self.state(), NOW, PRICING, Settings(reset_warning_s=-5))["warn"], 0)
        # The real countdown is unchanged by the warning setting.
        p = build_payload(self.state(), NOW, PRICING, Settings(reset_warning_s=60))
        self.assertEqual(p["acc"][0]["w"][0]["r"], 3600)

    def test_fractional_availability_near_exhaustion_is_not_one_hundred(self):
        st = self.state()
        st.accounts[0].windows[0].used_percent = 99.6
        st.accounts[0].windows[1].used_percent = 91.0
        p = build_payload(st, NOW, PRICING, Settings())
        self.assertEqual([w["u"] for w in p["acc"][0]["w"]], [99, 91])

    def test_seven_day_zero_left_forces_five_hour_zero_left(self):
        st = self.state()
        st.accounts[0].windows[0].used_percent = 37.0
        st.accounts[0].windows[1].used_percent = 100.0
        p = build_payload(st, NOW, PRICING, Settings())
        self.assertEqual([w["u"] for w in p["acc"][0]["w"]], [100, 100])

    def test_usage_aggregate_is_reused_for_an_unchanged_snapshot(self):
        st = self.state()
        st.records = [UsageRecord(NOW - 60, "claudeAgent", "m-priced", 1000, 0, 0, 100)]
        p1 = build_payload(st, NOW, PRICING, Settings())
        p2 = build_payload(st, NOW + 1, PRICING, Settings())
        self.assertIs(p1["use"], p2["use"])
        self.assertEqual(p1["use"], p2["use"])
        st.records = list(st.records) + [UsageRecord(NOW - 30, "claudeAgent", "m-priced", 10, 0, 0, 1)]
        p3 = build_payload(st, NOW + 2, PRICING, Settings())
        self.assertIsNot(p3["use"], p1["use"])
        self.assertGreater(p3["use"]["o1"], p1["use"]["o1"])


class DiscoveryCadenceTests(unittest.TestCase):
    def test_appends_are_read_at_once_and_new_directories_wait_for_rediscovery(self):
        line = lambda mid: json.dumps(
            {"type": "assistant", "timestamp": iso(time.time()), "requestId": "r" + mid,
             "message": {"id": mid, "model": "m", "usage": {"output_tokens": 1}}}
        ) + "\n"
        with tempfile.TemporaryDirectory() as d:
            root = Path(d)
            first = root / "p" / "a.jsonl"
            first.parent.mkdir()
            first.write_text(line("a"), encoding="utf-8")
            sc = SessionLogScanner(root, "claudeAgent", "claude", 7, discovery_s=30)
            sc.refresh(NOW)
            self.assertEqual(len(sc.records()), 1)

            with first.open("a", encoding="utf-8") as fh:
                fh.write(line("b"))
            sc.refresh(NOW + 1)  # cached discovery still reads the same file
            self.assertEqual(len(sc.records()), 2)

            second = root / "q" / "b.jsonl"
            second.parent.mkdir()
            second.write_text(line("c"), encoding="utf-8")
            sc.refresh(NOW + 5)
            self.assertEqual(len(sc.records()), 2)  # directory listing is cached
            sc.refresh(NOW + 31)
            self.assertEqual(len(sc.records()), 3)

            first.write_text("", encoding="utf-8")  # truncated: rescanned, not appended
            sc.refresh(NOW + 32)
            self.assertEqual(len(sc.records()), 1)
            for gone in (root / "p", root / "q"):
                for f in gone.iterdir():
                    f.unlink()
                gone.rmdir()
            sc.refresh(NOW + 33)  # cached directories now fail to list
            self.assertEqual(sc.records(), {})
            sc.refresh(NOW + 64)
            self.assertEqual(sc.records(), {})


if __name__ == "__main__":
    unittest.main()


class ProxyLineClockTests(unittest.TestCase):
    """The proxy line carries `ts` and the local UTC offset `tz` for the header clock."""

    def _source(self, ok_at: float) -> "cpamc.CpamcSource":
        src = cpamc.CpamcSource.__new__(cpamc.CpamcSource)  # skip key/profile loading
        src.key, src.profiles = "k", {}
        src._lock = __import__("threading").Lock()
        src._accounts, src._live, src._up, src._ok_at = [], {}, True, ok_at
        return src

    def test_line_includes_epoch_and_local_offset(self):
        line = self._source(time.time()).line()
        self.assertEqual(line["t"], "proxy")
        self.assertAlmostEqual(line["ts"], time.time(), delta=5)
        self.assertEqual(line["tz"], time.localtime(line["ts"]).tm_gmtoff or 0)

    def test_down_line_still_has_clock(self):
        src = self._source(0.0)
        line = src.line()
        self.assertEqual(line["up"], 0)
        self.assertIn("tz", line)


class ProxyExhaustionTests(unittest.TestCase):
    def test_codex_seven_day_zero_left_forces_five_hour_zero_left(self):
        accounts = [{"auth_index": "a1", "provider": "codex"}, {"auth_index": "a2", "provider": "codex"}]
        live = {
            "a1": {"windows": [{"pool": "main", "label": "5h", "rem": 80.0, "reset": NOW + 100, "len": 18000},
                               {"pool": "main", "label": "7d", "rem": 0.0, "reset": NOW + 900, "len": 604800}]},
            "a2": {"windows": [{"pool": "main", "label": "5h", "rem": 60.0, "reset": NOW + 100, "len": 18000},
                               {"pool": "main", "label": "7d", "rem": 0.4, "reset": NOW + 900, "len": 604800}]},
        }
        g = cpamc.pool_groups(accounts, live, {"codex": {}}, NOW)
        five = g[0]["p"][0]["w"][0]
        self.assertEqual(five["l"], "5h")
        self.assertEqual([q[0] for q in five["q"]], [0, 60])


class ProxyCooldownTests(unittest.TestCase):
    def test_quota_cooldown_zeroes_mapped_pool_despite_full_quota(self):
        wins = [{"pool": "flash", "label": "7d", "rem": 100.0, "reset": NOW + 9, "len": 604800},
                {"pool": "3p", "label": "7d", "rem": 100.0, "reset": NOW + 9, "len": 604800}]
        cd = [{"reason": "quota", "model_key": "gemini-4-neon-xhigh",
               "retry_at": "2099-01-01T00:00:00.123456789Z"}]
        out = cpamc.apply_cooldowns(wins, cd, {"gemini-4-neon": "flash"}, NOW)
        self.assertEqual([w["rem"] for w in out], [0.0, 100.0])
        self.assertGreater(out[0]["reset"], NOW)

    def test_unmapped_argon_cooldown_does_not_zero_neon_pool(self):
        wins = [{"pool": "flash", "label": "7d", "rem": 100.0, "reset": NOW + 9, "len": 604800}]
        cd = [{"reason": "quota", "model_key": "gemini-4-argon-high",
               "retry_at": "2099-01-01T00:00:00.123456789Z"}]
        out = cpamc.apply_cooldowns(wins, cd, {"gemini-4-neon": "flash"}, NOW)
        self.assertEqual(out[0]["rem"], 100.0)

    def test_expired_or_non_quota_cooldown_ignored(self):
        wins = [{"pool": "flash", "label": "7d", "rem": 100.0, "reset": 0, "len": 604800}]
        cd = [{"reason": "quota", "model_key": "gemini-4-neon-xhigh", "retry_at": "2000-01-01T00:00:00Z"},
              {"reason": "other", "model_key": "gemini-4-neon-xhigh", "retry_at": "2099-01-01T00:00:00Z"}]
        self.assertEqual(cpamc.apply_cooldowns(wins, cd, {"gemini-4-neon": "flash"}, NOW)[0]["rem"], 100.0)


class ProxyResetCreditTests(unittest.TestCase):
    def _accounts(self, n):
        return [{"auth_index": f"a{i}", "provider": "codex"} for i in range(n)]

    def test_banked_resets_sent_per_account_in_sector_order(self):
        live = {"a0": {"windows": [], "rc": 2}, "a1": {"windows": [], "rc": 0}}
        g = cpamc.pool_groups(self._accounts(2), live, {"codex": {}}, NOW)
        self.assertEqual(g[0]["rc"], [2, 0])

    def test_unknown_for_all_accounts_omits_rc(self):
        g = cpamc.pool_groups(self._accounts(2), {"a0": {"windows": []}, "a1": {"windows": []}}, {"codex": {}}, NOW)
        self.assertNotIn("rc", g[0])


class ProxyPercentTests(unittest.TestCase):
    """A sliver of quota (0.41%) is usable, not a 0% cooldown; only a true 0 is exhausted."""

    def test_sliver_shows_one_percent(self):
        self.assertEqual(cpamc._pct(0.41), 1)
        self.assertEqual(cpamc._pct(0.5), 1)

    def test_true_zero_stays_zero(self):
        self.assertEqual(cpamc._pct(0.0), 0)

    def test_normal_values_round(self):
        self.assertEqual(cpamc._pct(42.6), 43)


class ProxyAddressTests(unittest.TestCase):
    """CPAMC_URL: env var beats `.cpamc.env`, which beats the loopback default."""

    def _base(self, env: dict, file_text: str | None) -> str:
        with tempfile.TemporaryDirectory() as tmp:
            env_file = Path(tmp) / ".cpamc.env"
            if file_text is not None:
                env_file.write_text(file_text, encoding="utf-8")
            with mock.patch.dict("os.environ", env, clear=True), mock.patch.object(cpamc, "ENV_FILE", env_file):
                return cpamc.load_base()

    def test_default_is_loopback(self):
        self.assertEqual(self._base({}, None), cpamc.BASE)

    def test_file_beats_default_and_trailing_slash_is_dropped(self):
        self.assertEqual(self._base({}, "OTHER=x\nCPAMC_URL=http://10.0.0.5:8317/\n"), "http://10.0.0.5:8317")

    def test_env_beats_file(self):
        self.assertEqual(self._base({"CPAMC_URL": "http://10.0.0.9:8317"}, "CPAMC_URL=http://10.0.0.5:8317\n"),
                         "http://10.0.0.9:8317")
