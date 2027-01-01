import contextlib
import io
import json
from pathlib import Path
import unittest
from unittest.mock import patch
import urllib.error

from connect_cloudflare_schedule import connect, GitHub, GitHubError


class CloudflareScheduleTests(unittest.TestCase):
    def api(self, *, missing_variable=False, fail_secret=False):
        calls = []

        class API:
            def request(self, method, path, payload=None):
                calls.append((method, path, payload))
                if path.endswith('/public-key'):
                    return {'key': 'public-key', 'key_id': '123'}
                if fail_secret and method == 'PUT':
                    raise GitHubError(403)
                if missing_variable and method == 'GET':
                    raise GitHubError(404)
                return {}

        return API(), calls

    def test_secrets_are_encrypted_before_enabling_and_dispatch_is_history_only(self):
        settings = {'CLOUDFLARE_API_TOKEN': 'private-cloudflare-token',
                    'CLOUDFLARE_ACCOUNT_ID': 'a' * 32}
        for missing in (True, False):
            with self.subTest(missing=missing):
                api, calls = self.api(missing_variable=missing)
                output = io.StringIO()
                with contextlib.redirect_stdout(output):
                    connect(api, settings, encrypt=lambda key, value: 'sealed-' + str(len(value)))
                self.assertNotIn(settings['CLOUDFLARE_API_TOKEN'], output.getvalue() + json.dumps(calls))
                self.assertEqual([call[0] for call in calls[:3]], ['GET', 'PUT', 'PUT'])
                self.assertEqual(calls[-2][0], 'POST' if missing else 'PATCH')
                self.assertEqual(calls[-1][2]['inputs']['run_audit'], 'false')

    def test_secret_failure_does_not_enable_or_dispatch(self):
        api, calls = self.api(fail_secret=True)
        with self.assertRaises(GitHubError):
            connect(api, {'CLOUDFLARE_API_TOKEN': 'private'}, encrypt=lambda key, value: 'sealed')
        self.assertFalse(any('/variables' in path or '/dispatches' in path for _, path, _ in calls))

    def test_error_does_not_expose_remote_response_or_token(self):
        remote = urllib.error.HTTPError('https://api.github.com', 403,
                                        'private-github-token', {}, None)
        with patch('connect_cloudflare_schedule.urllib.request.urlopen', side_effect=remote):
            with self.assertRaises(GitHubError) as raised:
                GitHub('private-github-token').request('GET', '/actions/secrets/public-key')
        self.assertEqual(str(raised.exception), 'GitHub returned HTTP 403.')


if __name__ == '__main__':
    unittest.main()


class OnTimeSchedulerTests(unittest.TestCase):
    def test_scheduler_worker_fires_at_9am_and_6pm_ist_and_targets_the_daily_workflow(self):
        import re
        text = Path('scheduler/wrangler.jsonc').read_text(encoding='utf-8')
        config = json.loads(re.sub(r'^\s*//.*$', '', text, flags=re.M))
        self.assertEqual(config['name'], 'pagespeed-scheduler')
        self.assertEqual(config['main'], 'worker.js')
        self.assertEqual(config['triggers']['crons'], ['30 3 * * *', '30 12 * * *'])  # 9:00 AM / 6:00 PM IST
        self.assertFalse(config['workers_dev'])
        worker = Path('scheduler/worker.js').read_text(encoding='utf-8')
        self.assertIn('/actions/workflows/daily-pages.yml/dispatches', worker)
        self.assertIn("ref: 'main'", worker)
        self.assertNotIn('console.log(env', worker)

    def test_workflow_deploys_the_scheduler_only_when_its_token_exists(self):
        workflow = Path('.github/workflows/daily-pages.yml').read_text(encoding='utf-8')
        step = workflow.split('Keep the on-time daily scheduler up to date', 1)[1].split('\n  cleanup:', 1)[0]
        # The secret upload and the deploy must both target the scheduler Worker.
        self.assertIn('workingDirectory: scheduler', step)
        self.assertIn('command: deploy', step)
        self.assertNotIn('--config', step)
        self.assertIn("if: env.PAGESPEED_DISPATCH_TOKEN != ''", workflow)
        self.assertIn('GITHUB_DISPATCH_TOKEN: ${{ secrets.PAGESPEED_DISPATCH_TOKEN }}', workflow)
