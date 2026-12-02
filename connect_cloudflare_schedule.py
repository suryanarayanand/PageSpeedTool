"""Connect the existing GitHub schedule to the published Cloudflare report."""
import base64
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import subprocess
import urllib.error
import urllib.request

from publish_cloudflare_local import read_settings, SETTINGS_FILE

ROOT = Path(__file__).resolve().parent
REPOSITORY = 'suryanarayanand/PageSpeedTool'
WORKFLOW_URL = 'https://github.com/' + REPOSITORY + '/actions/workflows/daily-pages.yml'


class GitHubError(RuntimeError):
    def __init__(self, status):
        self.status = status
        super().__init__('GitHub returned HTTP ' + str(status) + '.')


class GitHub:
    def __init__(self, token):
        self.token = token

    def request(self, method, path, payload=None):
        data = json.dumps(payload).encode('utf-8') if payload is not None else None
        request = urllib.request.Request(
            'https://api.github.com/repos/' + REPOSITORY + path,
            data=data, method=method, headers={
                'Accept': 'application/vnd.github+json',
                'Authorization': 'Bearer ' + self.token,
                'Content-Type': 'application/json',
                'X-GitHub-Api-Version': '2026-03-10',
                'User-Agent': 'PageSpeedTool-schedule-setup',
            })
        try:
            with urllib.request.urlopen(request, timeout=40) as response:
                body = response.read()
                return json.loads(body) if body else {}
        except urllib.error.HTTPError as exc:
            # Remote response bodies can contain request details; never print them.
            raise GitHubError(exc.code) from None
        except (urllib.error.URLError, TimeoutError, OSError, ValueError):
            raise RuntimeError('The GitHub request was not confirmed. Check Actions before retrying.') from None


def saved_git_credential():
    result = subprocess.run(
        ['git', '-c', 'core.askPass=', 'credential', 'fill'], cwd=ROOT,
        input='url=https://github.com/' + REPOSITORY + '.git\n\n',
        text=True, stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
        env=dict(os.environ, GIT_TERMINAL_PROMPT='0'))
    fields = dict(line.split('=', 1) for line in result.stdout.splitlines() if '=' in line)
    if result.returncode or not fields.get('password'):
        raise RuntimeError('No saved GitHub credential was available. Use the repository Settings pages below.')
    return fields['password']


def encrypt_secret(public_key, value):
    # GitHub's documented sealed-box format; dependency is local setup only.
    from nacl import encoding, public
    key = public.PublicKey(public_key.encode('ascii'), encoding.Base64Encoder())
    encrypted = public.SealedBox(key).encrypt(value.encode('utf-8'))
    return base64.b64encode(encrypted).decode('ascii')


def connect(api, settings, encrypt=encrypt_secret):
    key = api.request('GET', '/actions/secrets/public-key')
    for name in ('CLOUDFLARE_API_TOKEN', 'CLOUDFLARE_ACCOUNT_ID'):
        api.request('PUT', '/actions/secrets/' + name, {
            'encrypted_value': encrypt(key['key'], settings[name]),
            'key_id': key['key_id'],
        })
        print('Stored encrypted GitHub secret: ' + name, flush=True)

    name = 'PAGESPEED_CLOUDFLARE_ENABLED'
    path = '/actions/variables/' + name
    try:
        api.request('GET', path)
    except GitHubError as exc:
        if exc.status != 404:
            raise
        api.request('POST', '/actions/variables', {'name': name, 'value': 'true'})
    else:
        api.request('PATCH', path, {'name': name, 'value': 'true'})
    print('Enabled Cloudflare publishing for scheduled runs.', flush=True)

    # Publish saved history first; do not collect an additional set of measurements.
    return api.request('POST', '/actions/workflows/daily-pages.yml/dispatches', {
        'ref': 'main', 'inputs': {'run_audit': 'false', 'article_count': '1',
                                'publications': 'TH,BL,FL,SS', 'devices': 'both',
                                'collector': 'auto', 'rss_feeds': ''},
    })


def main():
    settings = read_settings(SETTINGS_FILE)
    result = connect(GitHub(saved_git_credential()), settings)
    receipt = ROOT / 'artifacts' / 'cloudflare-schedule-setup.json'
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text(json.dumps({
        'configured_at_utc': datetime.now(timezone.utc).isoformat(),
        'status': 'configured_and_dispatch_accepted',
        'run_url': result.get('html_url') or WORKFLOW_URL,
    }, indent=2) + '\n', encoding='utf-8')
    print('\nGitHub accepted a publication of existing history. Deployment is pending.')
    print('Subsequent scheduled runs will publish to Cloudflare at the same address.')
    print('Check the Publish the separate progressive report job here: ' + WORKFLOW_URL)
    subprocess.run(['/usr/bin/open', WORKFLOW_URL], check=False)


if __name__ == '__main__':
    try:
        main()
    except (OSError, ValueError, KeyError, ImportError, RuntimeError) as exc:
        if isinstance(exc, RuntimeError):
            print(str(exc))
        else:
            print('The setup could not finish. No credential values are displayed.')
        print('If access was denied, the GitHub token needs Secrets, Variables and Actions write permissions.')
        print('Manual setup: https://github.com/' + REPOSITORY + '/settings/secrets/actions')
        print('Variables: https://github.com/' + REPOSITORY + '/settings/variables/actions')
        raise SystemExit(1)
