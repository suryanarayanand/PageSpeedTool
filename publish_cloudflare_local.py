"""Publish saved cloud reports using a private, local Cloudflare settings file."""
import argparse
from datetime import datetime, timezone
import json
import os
from pathlib import Path
import re
import shlex
import shutil
import subprocess
import tempfile

ROOT = Path(__file__).resolve().parent
SETTINGS_FILE = Path.home() / 'Desktop' / 'PageSpeed Cloudflare Settings.txt'


def read_settings(path):
    allowed = {'CLOUDFLARE_API_TOKEN', 'CLOUDFLARE_ACCOUNT_ID'}
    settings = {}
    for number, line in enumerate(Path(path).read_text(encoding='utf-8-sig').splitlines(), 1):
        line = line.strip()
        if not line or line.startswith('#'):
            continue
        name, separator, value = line.partition('=')
        name = name.strip()
        if not separator or name not in allowed or name in settings:
            raise ValueError('Check the setting name on line ' + str(number) + '.')
        try:
            words = shlex.split(value, comments=False)
        except ValueError:
            raise ValueError('Check the quoting on line ' + str(number) + '.') from None
        if len(words) != 1:
            raise ValueError('Enter one value after = on line ' + str(number) + '.')
        settings[name] = words[0]
    if not settings.get('CLOUDFLARE_API_TOKEN') or settings['CLOUDFLARE_API_TOKEN'] == 'PASTE_TOKEN_HERE':
        raise ValueError('Add your Cloudflare API token to the Desktop settings file first.')
    if not re.fullmatch(r'[a-fA-F0-9]{32}', settings.get('CLOUDFLARE_ACCOUNT_ID', '')):
        raise ValueError('Check CLOUDFLARE_ACCOUNT_ID in the Desktop settings file.')
    return settings


def publish(settings):
    from cloudflare_publish import prepare_site
    from pages_history import remote_head, restore_history
    from publish_static import publish_site

    npx = shutil.which('npx')
    if not npx:
        raise RuntimeError('Node.js/npx is missing. Use the Desktop Cloudflare launcher.')
    print('Reading the saved GitHub report history...', flush=True)
    head = remote_head(ROOT)
    if head is None:
        raise RuntimeError('The cloud history branch is unavailable. No site was published.')
    with tempfile.TemporaryDirectory(prefix='pagespeed-cloudflare-') as temporary:
        directory = Path(temporary)
        output, site = directory / 'reports', directory / 'site'
        count = restore_history(repository=ROOT, output=output, head=head)
        if not count:
            raise RuntimeError('No saved cloud runs were found. No site was published.')
        publish_site(site, output, 'suryanarayanand/PageSpeedTool')
        stats = prepare_site(site)
        config = json.loads((ROOT / 'wrangler.jsonc').read_text(encoding='utf-8'))
        config['assets']['directory'] = str(site)
        config_file = directory / 'wrangler.json'
        config_file.write_text(json.dumps(config), encoding='utf-8')
        environment = dict(os.environ, **settings, WRANGLER_SEND_METRICS='false')
        for name in ('PAGESPEED_API_KEY', 'CRUX_API_KEY'):
            environment.pop(name, None)
        print('Publishing ' + str(count) + ' saved runs to Cloudflare. The token is not displayed.', flush=True)
        result = subprocess.run([npx, '--yes', 'wrangler@4', 'deploy', '--config', str(config_file)],
                                env=environment, capture_output=True, text=True)
        token = settings['CLOUDFLARE_API_TOKEN']
        for text in (result.stdout, result.stderr):
            if text:
                print(text.replace(token, '[REDACTED]'), end='' if text.endswith('\n') else '\n')
        if result.returncode:
            raise RuntimeError('Cloudflare publishing failed. Review the message above.')
        urls = re.findall(r'https://[a-zA-Z0-9.-]+\.workers\.dev', result.stdout + result.stderr)
        url = next((value.rstrip('/') + '/' for value in urls
                    if value.startswith('https://' + config['name'] + '.')), None)
        if not url:
            raise RuntimeError('Cloudflare accepted the deployment but did not return its public URL. Check Workers & Pages.')
    receipt = ROOT / 'artifacts' / 'cloudflare-last-deployment.json'
    receipt.parent.mkdir(parents=True, exist_ok=True)
    receipt.write_text(json.dumps({'published_at_utc': datetime.now(timezone.utc).isoformat(),
                                  'report_url': url, 'history_commit': head, 'saved_runs': count,
                                  'files': stats['files']}, indent=2) + '\n', encoding='utf-8')
    print('\nPublished report: ' + url)
    print('For automatic daily updates, add the Cloudflare values to GitHub repository secrets and enable PAGESPEED_CLOUDFLARE_ENABLED.')
    subprocess.run(['/usr/bin/open', url], check=False)
    return url


if __name__ == '__main__':
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--settings', type=Path, default=SETTINGS_FILE)
    args = parser.parse_args()
    try:
        publish(read_settings(args.settings))
    except (OSError, ValueError, RuntimeError) as exc:
        parser.exit(1, str(exc) + '\n')
