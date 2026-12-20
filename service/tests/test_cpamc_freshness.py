"""Offline checks for quota observation freshness, independent of link polling."""
import sys
import time
import unittest
from types import SimpleNamespace
from pathlib import Path
from unittest.mock import patch

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from aimon.sources import cpamc

NOW = 1_795_360_000.0


class QuotaFreshnessTests(unittest.TestCase):
    def setUp(self):
        with patch.object(cpamc, 'load_key', return_value='offline'):
            self.src = cpamc.CpamcSource(base='http://offline.invalid')
        self.src.profiles = {'antigravity': {
            'provider': 'antigravity',
            'request': {'method': 'POST', 'url': 'http://offline.invalid/quota', 'header': {}},
            'windows': [
                {'pool': 'main', 'label': '5h', 'path': 'session', 'remaining': 'left'},
                {'pool': 'main', 'label': '7d', 'path': 'week', 'remaining': 'left'},
            ],
        }}
        self.accounts = [{'auth_index': 'example-1', 'provider': 'antigravity', 'status': 'active'}]
        self.src._call = lambda *a, **kw: {'files': self.accounts}
        self.windows = [{'pool': 'main', 'label': '5h', 'rem': 0, 'reset': NOW+18000, 'len': 18000}]
        self.src._live_one = lambda *a: {'windows': self.windows, 'probe_ok': True}

    def poll(self, at):
        with patch.object(cpamc.time, 'time', return_value=at):
            self.src.poll_once()
            return self.src.line()

    def fail_after_success(self, auth=False):
        self.poll(NOW)
        self.src._live_one = lambda *a: {'windows': None, 'auth_failed': auth}
        return self.poll(NOW+301)

    def test_failure_keeps_zero_and_timestamp_but_warns(self):
        line = self.fail_after_success()
        self.assertEqual(self.src._live['example-1'].get('checked_at'), NOW)
        self.assertEqual(line['g'][0]['p'][0]['w'][0]['r'], 0)
        self.assertEqual((line['qa'], line['qs'], line['attn']), (301, 1, 1))
        self.assertEqual((line['g'][0]['age'], line['g'][0]['st']), (301, 1))

    def test_auth_failure_keeps_last_good_values(self):
        line = self.fail_after_success(auth=True)
        self.assertEqual(line['g'][0]['p'][0]['w'][0]['r'], 0)
        self.assertEqual(line['qs'], 1)

    def test_account_poll_cannot_clear_quota_failure_or_renew_age(self):
        self.fail_after_success()
        line = self.poll(NOW+310)
        self.assertEqual((line['age'], line['qa'], line['qs']), (0, 310, 1))

    def test_recovery_requires_successful_quota_probe(self):
        self.fail_after_success(auth=True)
        self.src._live_one = lambda *a: {'windows': self.windows, 'probe_ok': True}
        line = self.poll(NOW+602)
        self.assertEqual((line['qa'], line['qs'], line['attn']), (0, 0, 0))

    def test_claude_rate_limit_waits_per_account_then_resumes(self):
        self.src.profiles = {'claude': cpamc.load_profiles()['claude']}
        self.accounts[:] = [{'auth_index': index, 'provider': 'claude'} for index in ('limited', 'healthy')]
        del self.src._live_one
        success = {'status_code': 200, 'body': {'five_hour': {'utilization': 25}}}
        limited = {'status_code': 429, 'header': {'Retry-After': ['2400']}}
        responses = [success, success, limited, success, success, success, success]
        with patch.object(self.src, '_api_call', side_effect=responses) as probe:
            self.assertEqual(self.poll(NOW)['qs'], 0)
            self.assertEqual(self.src.quota_rate_limits(), {})
            self.assertEqual(self.poll(NOW+300)['qs'], 1)
            self.assertEqual(self.src.quota_rate_limits(), {
                'claude': {'accounts': 1, 'next_retry_at': NOW+2700},
            })
            self.assertEqual(self.poll(NOW+600)['qs'], 1)
            self.assertEqual(self.src._live['limited']['checked_at'], NOW)
            self.assertEqual(self.src._live['healthy']['checked_at'], NOW+600)
            self.assertEqual([call.args[0]['auth_index'] for call in probe.call_args_list[4:]], ['healthy'])
            self.assertEqual(self.poll(NOW+2700)['qs'], 0)
            self.assertEqual(self.src.quota_rate_limits(), {})

    def test_time_alone_expires_reading(self):
        self.poll(NOW)
        with patch.object(cpamc.time, 'time', return_value=NOW+361):
            line = self.src.line()
        self.assertEqual((line['qa'], line['qs']), (361, 1))

    def test_claude_partial_pool_excludes_cached_failures_until_recovery(self):
        self.src.profiles = {'claude': cpamc.load_profiles()['claude']}
        self.accounts[:] = [{'auth_index': index, 'provider': 'claude'}
                            for index in ('auth', 'healthy', 'limited', 'overdue')]
        del self.src._live_one

        def usage(used, reset):
            return {'status_code': 200, 'body': {
                'five_hour': {'utilization': used, 'resets_at': reset},
                'seven_day': {'utilization': used, 'resets_at': reset},
            }}

        cached = usage(100, NOW+3600)
        current = usage(25, NOW+7200)
        limited = {'status_code': 429, 'header': {'Retry-After': ['600']}}
        with patch.object(self.src, '_api_call', side_effect=[
            cached, cached, cached, cached, {'status_code': 401}, current, limited,
            current, current, current, current,
        ]):
            self.assertEqual(self.poll(NOW)['qs'], 0)
            self.src._next_live_at['overdue'] = NOW+905
            self.poll(NOW+305)
            line = self.poll(NOW+366)
            group = line['g'][0]
            for window in group['p'][0]['w']:
                # r prefers current readings; z keeps the cached accounts' sooner reset.
                self.assertEqual((window['r'], window['z']), (75, NOW+3600))
                self.assertEqual(window['q'], [[0, NOW+3600], [75, NOW+7200],
                                               [0, NOW+3600], [0, NOW+3600]])
            self.assertEqual((line['qs'], group['qc'], group['qf']), (1, 1, 0b0010))
            group = self.poll(NOW+905)['g'][0]
            self.assertEqual((group['st'], group['qc']), (0, 4))

    def test_claude_partial_pool_retains_a_window_only_cached_accounts_report(self):
        self.src.profiles = {'claude': cpamc.load_profiles()['claude']}
        self.accounts[:] = [{'auth_index': index, 'provider': 'claude'} for index in ('cached', 'current')]
        self.src._live_one = lambda *_: {'windows': [
            *self.windows, {'pool': 'main', 'label': '7d', 'rem': 18, 'reset': NOW+7200, 'len': 604800},
        ], 'probe_ok': True}
        self.poll(NOW)
        self.src._live_one = lambda account, _: (
            {'windows': self.windows, 'probe_ok': True} if account['auth_index'] == 'current' else {'windows': None}
        )
        windows = self.poll(NOW+305)['g'][0]['p'][0]['w']
        self.assertNotIn('st', windows[0])
        self.assertEqual((windows[1]['r'], windows[1]['z'], windows[1]['st']), (18, NOW+7200, 1))

    def test_claude_waits_for_all_rejected_windows_after_startup(self):
        self.src.profiles = {'claude': cpamc.load_profiles()['claude']}
        prefix = 'Anthropic-Ratelimit-Unified-'
        signals = {prefix + 'Status': 'rejected',
                   prefix + '5h-Status': 'rejected', prefix + '5h-Reset': str(int(NOW+3600)),
                   prefix + '7d-Status': 'rejected', prefix + '7d-Reset': str(int(NOW+7200))}
        self.accounts[:] = [
            {'auth_index': 'limited', 'provider': 'claude', 'quota': {'signals': signals}},
            {'auth_index': 'healthy', 'provider': 'claude'},
        ]
        success = {'windows': self.windows, 'probe_ok': True}
        with patch.object(self.src, '_live_one', return_value=success) as probe:
            for at in (NOW, NOW+3600, NOW+7199):
                self.poll(at)
                self.assertEqual(self.src.quota_rate_limits(), {
                    'claude': {'accounts': 1, 'next_retry_at': NOW+7200},
                })
            # The limited account is still rechecked on the slow pace to catch an early reset.
            self.assertEqual([call.args[0]['auth_index'] for call in probe.call_args_list],
                             ['limited', 'healthy'] * 3)
            self.assertEqual(self.poll(NOW+7200)['qs'], 0)
            self.assertEqual(probe.call_args.args[0]['auth_index'], 'limited')
            self.assertEqual(self.src.quota_rate_limits(), {})

    def test_claude_uses_short_reset_and_can_react_to_new_signals(self):
        self.src.profiles = {'claude': cpamc.load_profiles()['claude']}
        prefix = 'Anthropic-Ratelimit-Unified-'
        signals = {prefix + 'Status': 'rejected',
                   prefix + '5h-Status': 'rejected', prefix + '5h-Reset': str(int(NOW+1200)),
                   prefix + '7d-Status': 'allowed', prefix + '7d-Reset': str(int(NOW+7200))}
        self.accounts[:] = [{'auth_index': 'limited', 'provider': 'claude', 'quota': {'signals': signals}}]
        with patch.object(self.src, '_live_one', return_value={'windows': self.windows, 'probe_ok': True}) as probe:
            self.poll(NOW)
            self.assertEqual(self.src.quota_rate_limits()['claude']['next_retry_at'], NOW+1200)
            self.assertEqual(probe.call_count, 1)  # startup check; still limited
            signals[prefix + 'Status'] = 'allowed'
            self.assertEqual(self.poll(NOW+5)['qs'], 0)
            self.assertEqual(probe.call_count, 2)
            self.assertEqual(self.src.quota_rate_limits(), {})

    def test_confirmed_claude_quota_is_current_until_its_reset(self):
        self.src.profiles = {'claude': cpamc.load_profiles()['claude']}
        prefix = 'Anthropic-Ratelimit-Unified-'
        for limit in ('5h', '7d'):
            with self.subTest(limit=limit):
                reset = NOW+7200
                signals = {
                    prefix + 'Status': 'rejected',
                    prefix + '5h-Status': 'rejected' if limit == '5h' else 'allowed',
                    prefix + '5h-Reset': str(int(reset if limit == '5h' else NOW-60)),
                    prefix + '5h-Utilization': '1' if limit == '5h' else '0',
                    prefix + '7d-Status': 'rejected' if limit == '7d' else 'allowed',
                    prefix + '7d-Reset': str(int(reset if limit == '7d' else NOW+86400)),
                    prefix + '7d-Utilization': '1' if limit == '7d' else '0.66',
                }
                self.accounts[:] = [{
                    'auth_index': limit, 'provider': 'claude', 'quota': {'signals': signals},
                }]
                with patch.object(self.src, '_live_one', return_value={'windows': None}) as probe:
                    group = self.poll(reset-1)['g'][0]
                    self.assertEqual(group['st'], 0)
                    self.assertEqual([w['r'] for w in group['p'][0]['w']], [0, 34 if limit == '5h' else 0])
                    self.assertEqual(probe.call_count, 1)  # a failed recheck keeps the confirmed limit
                    self.assertEqual(self.poll(reset)['g'][0]['st'], 1)
                    self.assertEqual(probe.call_count, 2)

    def test_cached_account_sooner_reset_sets_countdown(self):
        self.src.profiles = {'claude': cpamc.load_profiles()['claude']}
        self.accounts[:] = [{'auth_index': index, 'provider': 'claude'} for index in ('soon', 'late')]

        def windows(reset):
            return [{'pool': 'main', 'label': '5h', 'rem': 40, 'reset': reset, 'len': 18000},
                    {'pool': 'main', 'label': '7d', 'rem': 60, 'reset': reset, 'len': 604800}]

        self.src._live_one = lambda account, _: {
            'windows': windows(NOW+3600 if account['auth_index'] == 'soon' else NOW+9000), 'probe_ok': True}
        self.poll(NOW)
        self.src._live_one = lambda account, _: (
            {'windows': None} if account['auth_index'] == 'soon'
            else {'windows': windows(NOW+9000), 'probe_ok': True})
        group = self.poll(NOW+305)['g'][0]
        self.assertEqual(group['qf'], 0b01)  # accounts sort by auth_index: late, soon
        for window in group['p'][0]['w']:
            self.assertEqual(window['z'], NOW+3600)

    def test_claude_over_limit_utilization_stays_current(self):
        self.src.profiles = {'claude': cpamc.load_profiles()['claude']}
        prefix = 'Anthropic-Ratelimit-Unified-'
        signals = {
            prefix + 'Status': 'rejected',
            prefix + '5h-Status': 'allowed', prefix + '5h-Reset': str(int(NOW-60)),
            prefix + '5h-Utilization': '0',
            prefix + '7d-Status': 'rejected', prefix + '7d-Reset': str(int(NOW+7200)),
            prefix + '7d-Utilization': '1.07',
        }
        self.accounts[:] = [{'auth_index': 'over', 'provider': 'claude', 'quota': {'signals': signals}}]
        with patch.object(self.src, '_live_one', return_value={'windows': None}) as probe:
            group = self.poll(NOW)['g'][0]
            self.assertEqual((group['st'], group['qc']), (0, 1))
            self.assertEqual([(w['r'], w['z']) for w in group['p'][0]['w']],
                             [(0, NOW+7200), (0, NOW+7200)])
            probe.assert_called_once()

    def test_rejected_claude_rechecks_slowly_and_sees_early_reset(self):
        self.src.profiles = {'claude': cpamc.load_profiles()['claude']}
        prefix = 'Anthropic-Ratelimit-Unified-'
        signals = {
            prefix + 'Status': 'rejected',
            prefix + '5h-Status': 'allowed', prefix + '5h-Reset': str(int(NOW+600)),
            prefix + '5h-Utilization': '0.2',
            prefix + '7d-Status': 'rejected', prefix + '7d-Reset': str(int(NOW+86400)),
            prefix + '7d-Utilization': '1',
        }
        self.accounts[:] = [{'auth_index': 'limited', 'provider': 'claude', 'quota': {'signals': signals}}]

        def windows(weekly_left, weekly_reset):
            return {'windows': [
                {'pool': 'main', 'label': '5h', 'rem': 90, 'reset': NOW+18000, 'len': 18000},
                {'pool': 'main', 'label': '7d', 'rem': weekly_left, 'reset': weekly_reset, 'len': 604800},
            ], 'probe_ok': True}

        still_limited, reset_early = windows(0, NOW+86400), windows(100, NOW+605700)
        with patch.object(self.src, '_live_one', side_effect=[still_limited, reset_early, reset_early]) as probe:
            self.poll(NOW)
            self.poll(NOW+899)
            self.assertEqual(probe.call_count, 1)
            self.assertEqual(self.src.quota_rate_limits()['claude']['next_retry_at'], NOW+86400)
            # CPAMC's headers still say rejected; the fresh probe shows the early reset.
            weekly = self.poll(NOW+900)['g'][0]['p'][0]['w'][1]
            self.assertEqual(probe.call_count, 2)
            self.assertEqual((weekly['r'], weekly['z']), (100, NOW+605700))
            self.assertEqual(self.src.quota_rate_limits(), {})
            self.poll(NOW+1199)
            self.assertEqual(probe.call_count, 2)
            self.assertEqual(self.poll(NOW+1200)['qs'], 0)  # back on the normal pace
            self.assertEqual(probe.call_count, 3)

    def test_startup_unknown_is_not_zero_age(self):
        self.src._live_one = lambda *a: {'windows': None}
        line = self.poll(NOW)
        self.assertEqual((line['qa'], line['qs'], line['g'][0]['age']), (-1, 1, -1))

    def test_oldest_account_and_disabled_account(self):
        self.poll(NOW)
        self.accounts.append({'auth_index': 'example-2', 'provider': 'antigravity', 'status': 'active'})
        line = self.poll(NOW+100)
        self.assertEqual(line['qa'], 100)
        self.accounts[0]['disabled'] = True
        line = self.poll(NOW+110)
        self.assertEqual((line['qa'], line['g'][0]['c']), (10, 1))

    def test_account_removal_drops_its_age(self):
        self.poll(NOW)
        self.accounts = []
        line = self.poll(NOW+500)
        self.assertEqual(line['g'], [])
        self.assertEqual(line['qs'], 0)

    def test_account_list_outage_preserves_age_and_warns(self):
        self.poll(NOW)
        def fail(*a, **kw):
            raise OSError('offline')
        self.src._call = fail
        line = self.poll(NOW+301)
        self.assertEqual((line['up'], line['qa'], line['qs']), (0, 301, 1))

    def test_success_time_is_after_request_completion(self):
        def complete(*a):
            clock.return_value = NOW+20
            return {'windows': self.windows, 'probe_ok': True}
        self.src._live_one = complete
        with patch.object(cpamc.time, 'time', return_value=NOW) as clock:
            self.src.poll_once()
        self.assertEqual(self.src._live['example-1'].get('checked_at'), NOW+20)

    def test_partial_response_is_not_a_successful_observation(self):
        self.src._call = lambda *a, **kw: {'status_code': 200, 'body': {'session': {'left': 1}}}
        result = cpamc.CpamcSource._live_one(self.src, self.accounts[0], self.src.profiles['antigravity'])
        self.assertIsNone(result['windows'])
        self.assertFalse(result.get('probe_ok', False))

    def test_disabled_optional_bucket_is_not_missing(self):
        profile = self.src.profiles['antigravity']
        profile['windows'][0]['skip_if'] = 'disabled'
        self.src._call = lambda *a, **kw: {'status_code': 200, 'body': {
            'session': {'disabled': True}, 'week': {'left': 0.5}}}
        result = cpamc.CpamcSource._live_one(self.src, self.accounts[0], profile)
        self.assertTrue(result.get('probe_ok'))
        self.assertEqual(len(result['windows']), 1)

    def test_optional_absent_week_is_allowed(self):
        profile = self.src.profiles['antigravity']
        profile['windows'][1]['optional'] = True
        self.src._call = lambda *a, **kw: {'status_code': 200, 'body': {'session': {'left': 1}}}
        result = cpamc.CpamcSource._live_one(self.src, self.accounts[0], profile)
        self.assertTrue(result.get('probe_ok'))
        self.assertEqual(len(result['windows']), 1)

    def test_parser_exception_warns_and_other_account_still_updates(self):
        self.poll(NOW)
        self.accounts.append({'auth_index': 'example-2', 'provider': 'antigravity', 'status': 'active'})
        def probe(acc, profile):
            if acc['auth_index'] == 'example-1':
                raise ValueError('invalid numeric quota')
            return {'windows': self.windows, 'probe_ok': True}
        self.src._live_one = probe
        line = self.poll(NOW+301)
        self.assertEqual(line['qs'], 1)
        self.assertEqual(self.src._live['example-1']['checked_at'], NOW)
        self.assertFalse(self.src._live['example-1']['probe_ok'])
        self.assertEqual(self.src._live['example-2']['checked_at'], NOW+301)

    def test_profiles_allow_real_single_window_plans(self):
        profiles = cpamc.load_profiles()
        bodies = {
            'codex': {'rate_limit': {'primary_window': {'used_percent': 25, 'limit_window_seconds': 2592000}}},
            'claude': {'five_hour': {'utilization': 25}},
            'antigravity': {'groups': [{'buckets': [
                {'bucketId': 'gemini-5h', 'remainingFraction': 0.75},
                {'bucketId': 'gemini-weekly', 'remainingFraction': 0.5}]}]},
        }
        for provider, body in bodies.items():
            with self.subTest(provider=provider):
                self.src._call = lambda *a, **kw: {'status_code': 200, 'body': body}
                result = cpamc.CpamcSource._live_one(self.src, self.accounts[0], profiles[provider])
                self.assertTrue(result.get('probe_ok'))

    def test_health_exposes_failed_quota_even_with_live_usb_ack(self):
        from aimon.server import App
        app = App.__new__(App)
        app.cpamc = self.src
        app.collector = SimpleNamespace(snapshot=lambda: SimpleNamespace(errors={}, refreshed_at=NOW))
        app.serial = SimpleNamespace(connected_port='offline', paused=False, last_push=NOW,
                                     last_ack=NOW, device_hello='offline')
        app.started = NOW
        app.brightness = None
        self.fail_after_success()
        with patch('aimon.server.build_brightness_status', return_value={}):
            health = app.health()
        self.assertIn('cpamc', health['source_errors'])
        self.assertEqual(health['proxy_quota_rate_limits'], {})
        self.assertEqual(health['proxy']['qs'], 1)
        self.assertTrue(health['ok'])  # liveness is separate

    def test_claude_inventory_is_forwarded_without_identifiers(self):
        profile = cpamc.load_profiles()['claude']
        body = {'five_hour': {'utilization': 25}, 'cedar_ember': {'eligible': True, 'grants': [
            {'id': 'not-for-display', 'resets_left': 2, 'usable_now': True,
             'ends_at': '2027-01-16T08:00:00Z'}]}}
        self.src._call = lambda *a, **kw: {'status_code': 200, 'body': body}
        with patch.object(cpamc.time, 'time', return_value=NOW):
            result = cpamc.CpamcSource._live_one(self.src, self.accounts[0], profile)
        self.assertEqual(result['rc'], 2)
        self.assertGreater(result['rx'], NOW)
        self.assertNotIn('not-for-display', str(result))

    def test_missing_claude_inventory_keeps_quota_but_unknown_reset_count(self):
        profile = cpamc.load_profiles()['claude']
        self.src._call = lambda *a, **kw: {'status_code': 200, 'body': {'five_hour': {'utilization': 25}}}
        result = cpamc.CpamcSource._live_one(self.src, self.accounts[0], profile)
        self.assertTrue(result['probe_ok'])
        self.assertEqual((result['rc'], result['rx']), (-1, 0))


class DirectAntigravityProxyTests(unittest.TestCase):
    def _write_settings(self, home: Path, instances: dict) -> None:
        (home / 'userdata').mkdir(parents=True, exist_ok=True)
        (home / 'userdata' / 'settings.json').write_text(
            __import__('json').dumps({'providerInstances': instances}), encoding='utf-8'
        )

    def _write_oauth(self, home: Path, profile: str, access_token: str, expiry_s: float) -> None:
        acp = home / 'userdata' / 'providers' / 'antigravity' / profile / 'antigravity-acp'
        acp.mkdir(parents=True, exist_ok=True)
        iso = time.strftime('%Y-%m-%dT%H:%M:%S.000Z', time.gmtime(expiry_s))
        (acp / 'antigravity-oauth-token').write_text(
            __import__('json').dumps({'auth_method': 'consumer', 'token': {'access_token': access_token, 'expiry': iso}}),
            encoding='utf-8',
        )

    def _body(self, frac: float) -> dict:
        return {'groups': [{'buckets': [
            {'bucketId': 'gemini-5h', 'remainingFraction': frac, 'resetTime': '2026-12-01T00:00:00Z'},
            {'bucketId': 'gemini-weekly', 'remainingFraction': frac, 'resetTime': '2026-12-05T00:00:00Z'},
        ]}]}

    def test_switches_active_profile_omits_when_disabled_and_recovers_after_expiry(self):
        import tempfile
        import urllib.request
        from aimon.sources import antigravity

        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            p1 = antigravity.profile_dir_key('antigravity')
            p2 = antigravity.profile_dir_key('antigravity_2')
            self._write_settings(home, {
                'antigravity': {'driver': 'antigravity', 'enabled': True},
                'antigravity_2': {'driver': 'antigravity', 'enabled': False},
            })
            self._write_oauth(home, p1, 'tok-a', NOW + 3600)
            self._write_oauth(home, p2, 'tok-b', NOW + 3600)

            with patch.object(cpamc, 'load_key', return_value='offline'):
                src = cpamc.CpamcSource(base='http://offline.invalid', t3_home=home, direct_enabled=True)
            src.profiles = {'antigravity': cpamc.load_profiles()['antigravity']}
            src._call = lambda *a, **kw: {'files': []}

            seen_auth: list[str] = []

            class FakeResp:
                def __init__(self, payload: dict):
                    self.status = 200
                    self._raw = __import__('json').dumps(payload).encode()

                def __enter__(self):
                    return self

                def __exit__(self, *a):
                    return False

                def read(self, _n=-1):
                    return self._raw

            def fake_urlopen(req, timeout=15):
                auth = req.headers.get('Authorization', '')
                seen_auth.append(auth)
                token = auth.split(' ', 1)[-1]
                frac = {'tok-a': 0.8, 'tok-b': 0.3, 'tok-a2': 0.4, 'tok-a-fresh': 0.9}[token]
                return FakeResp(self._body(frac))

            def poll(at):
                with patch.object(cpamc.time, 'time', return_value=at), \
                     patch.object(urllib.request, 'urlopen', side_effect=fake_urlopen), \
                     patch.object(antigravity, 'refresh_access_token', side_effect=AssertionError('must not refresh')):
                    src.poll_once()
                    return src.line()

            # Active profile 1
            line = poll(NOW)
            self.assertEqual([g['n'] for g in line['g']], ['Antigrav'])
            self.assertEqual(line['g'][0]['p'][0]['w'][0]['r'], 80)
            self.assertIn('t3:' + p1, src._live)

            # Flip enabled instance to profile 2 -> old live entry evicted, new one probed
            self._write_settings(home, {
                'antigravity': {'driver': 'antigravity', 'enabled': False},
                'antigravity_2': {'driver': 'antigravity', 'enabled': True},
            })
            line = poll(NOW + 5)
            self.assertEqual(line['g'][0]['p'][0]['w'][0]['r'], 30)
            self.assertNotIn('t3:' + p1, src._live)
            self.assertNotIn('t3:' + p1, src._direct_tokens)
            self.assertIn('t3:' + p2, src._live)

            # Disable all Antigravity instances -> omitted cleanly
            self._write_settings(home, {
                'antigravity': {'driver': 'antigravity', 'enabled': False},
                'antigravity_2': {'driver': 'antigravity', 'enabled': False},
            })
            line = poll(NOW + 10)
            self.assertEqual(line['g'], [])
            self.assertEqual(src._live, {})
            self.assertEqual(src._direct_tokens, {})

            # Re-enable profile 1 with token that expires after NOW+300
            self._write_oauth(home, p1, 'tok-a2', NOW + 200)
            self._write_settings(home, {
                'antigravity': {'driver': 'antigravity', 'enabled': True},
                'antigravity_2': {'driver': 'antigravity', 'enabled': False},
            })
            line = poll(NOW + 15)
            self.assertEqual(line['g'][0]['p'][0]['w'][0]['r'], 40)
            count_before_expiry = len(seen_auth)

            # Past expiry and cadence: does NOT call Google or set auth_failed, retains last-good as stale
            line = poll(NOW + 320)
            self.assertEqual(len(seen_auth), count_before_expiry)
            self.assertEqual(line['g'][0]['p'][0]['w'][0]['r'], 40)
            self.assertEqual(line['g'][0]['st'], 1)
            self.assertFalse(src._live['t3:' + p1]['auth_failed'])

            # Once agy refreshes the oauth token on disk, recover immediately on the next 5 s poll
            self._write_oauth(home, p1, 'tok-a-fresh', NOW + 4000)
            line = poll(NOW + 325)
            self.assertEqual(len(seen_auth), count_before_expiry + 1)
            self.assertEqual(line['g'][0]['st'], 0)
            self.assertEqual(line['g'][0]['p'][0]['w'][0]['r'], 90)

    def test_default_makes_no_google_calls_even_with_a_valid_login(self):
        """Owner 2026-12-01: off by default, so agy's login never leaves agy."""
        import tempfile
        import urllib.request
        from aimon.sources import antigravity

        with tempfile.TemporaryDirectory() as d:
            home = Path(d)
            self._write_settings(home, {'antigravity': {'driver': 'antigravity', 'enabled': True}})
            self._write_oauth(home, antigravity.profile_dir_key('antigravity'), 'tok-a', NOW + 3600)
            with patch.object(cpamc, 'load_key', return_value='offline'):
                src = cpamc.CpamcSource(base='http://offline.invalid', t3_home=home)
            src.profiles = {'antigravity': cpamc.load_profiles()['antigravity']}
            # CPAMC still lists a proxied Antigravity account; it must stay ignored too.
            src._call = lambda *a, **kw: {'files': [{'auth_index': 'cpamc-1', 'provider': 'antigravity', 'status': 'active'}]}
            with patch.object(cpamc.time, 'time', return_value=NOW), \
                 patch.object(urllib.request, 'urlopen', side_effect=AssertionError('no Google call')), \
                 patch.object(antigravity, 'refresh_access_token', side_effect=AssertionError('no refresh')):
                src.poll_once()
            self.assertEqual(src.line()['g'], [])
            self.assertEqual(src._direct_tokens, {})


if __name__ == '__main__':
    unittest.main()
