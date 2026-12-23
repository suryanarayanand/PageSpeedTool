"""Run the chosen article count on a cloud runner, without a client browser."""
import json
import math
import os
from html import escape
from pathlib import Path

from engine import ROOT, OUTPUT, METRICS, run, validate_config


def audit_config(environment=None):
    environment = os.environ if environment is None else environment
    config = json.loads((ROOT / 'config.json').read_text(encoding='utf-8'))
    config['sample_size'] = int(environment.get('ARTICLE_COUNT') or config['sample_size'])
    feeds_text = environment.get('RSS_FEEDS', '').strip()
    if feeds_text:
        try:
            feeds = json.loads(feeds_text)
        except json.JSONDecodeError:
            raise ValueError('RSS feeds must be a JSON object, for example {"BL": ["https://example.com/feed.rss"]}.') from None
        if not isinstance(feeds, dict):
            raise ValueError('RSS feeds must be a JSON object keyed by publication name.')
        if feeds:
            overrides = validate_config(dict(config, feeds=feeds))['feeds']
            config['feeds'].update(overrides)
    sites = environment.get('PUBLICATIONS', '').strip()
    if sites:
        requested = [name.strip() for name in sites.split(',') if name.strip()]
        unknown = set(requested) - set(config['feeds'])
        if unknown:
            raise ValueError('No RSS feed configured for: ' + ', '.join(sorted(unknown)))
        config['feeds'] = {name: config['feeds'][name] for name in requested}
    devices = environment.get('DEVICES', 'both') or 'both'
    config['strategies'] = ['mobile', 'desktop'] if devices == 'both' else [devices]
    collector = environment.get('COLLECTOR', 'auto') or 'auto'
    if collector == 'auto':
        collector = 'api' if environment.get('PAGESPEED_API_KEY') else 'browser'
    if collector == 'api' and not environment.get('PAGESPEED_API_KEY'):
        raise ValueError('Set the PAGESPEED_API_KEY repository secret, or use the auto/browser collector.')
    config['collector'] = collector
    return validate_config(config)


def measurements_ready(state):
    rows = state.get('results', [])
    expected = len(state.get('samples', [])) * len(state.get('config', {}).get('strategies', []))
    return (expected > 0 and len(rows) == expected and state.get('status') == 'Complete'
            and not state.get('errors') and all(row.get('Status') == 'OK' and
                all(type(row.get(metric)) in (int, float) and math.isfinite(row[metric])
                    for metric in METRICS[5:]) for row in rows))


def summarize_audit(state):
    rows = state['results']
    measured = sum(any(row.get(metric) is not None for metric in METRICS) for row in rows)
    errors = list(dict.fromkeys(str(row['Error']) for row in rows + state.get('errors', []) if row.get('Error')))
    ready = measurements_ready(state)
    # Publish every complete check; missing checks stay N/A with their error.
    complete = sum(row.get('Status') == 'OK' and type(row.get('Performance')) in (int, float)
                   and math.isfinite(row['Performance']) for row in rows)
    output = os.getenv('GITHUB_OUTPUT')
    if output:
        status = state['status'] if state['status'] in {'Complete', 'Partial', 'Failed'} else 'Unknown'
        with Path(output).open('a', encoding='utf-8') as handle:
            handle.write('measurements_ready=' + str(ready).lower() + '\n')
            handle.write('measurement_status=' + status + '\n')
            handle.write('measured_checks=' + str(measured) + '\n')
            handle.write('total_checks=' + str(len(rows)) + '\n')
            handle.write('complete_checks=' + str(complete) + '\n')
            handle.write('publishable=' + str(complete > 0).lower() + '\n')
    print('Measurement status:', state['status'], '| Checks with measurements:', str(measured) + '/' + str(len(rows)), flush=True)
    if not measured:
        print('::warning::No new measurements were collected. The attempt is saved with failure details; publication is held.')
    elif state['status'] != 'Complete':
        print('::warning::Some measurements are unavailable. Complete checks are published; missing checks show N/A with their error.')
    if errors:
        print('Measurement errors:', json.dumps(errors[:3], ensure_ascii=True), flush=True)
    destination = os.getenv('GITHUB_STEP_SUMMARY')
    if destination:
        lines = ['## PageSpeed measurement results',
                 '**Measurement status: ' + escape(state['status']) + '**',
                 str(measured) + '/' + str(len(rows)) + ' checks returned measurements.',
                 str(complete) + '/' + str(len(rows)) + ' checks have complete Lighthouse results.',
                 '**All checks complete: ' + ('Yes' if ready else 'No') + '**',
                 '**Published: ' + ('Yes, complete checks; missing checks show N/A' if complete else 'No, no complete checks') + '**',
                 'Run: `' + escape(state['id']) + '`',
                 'New audit publication requires complete Lighthouse results. Failed attempts remain in history; a publish-only run can rebuild explicitly selected saved history.']
        if errors:
            lines.append('### Measurement errors')
            lines.extend('- ' + escape(error[:1500]).replace('\n', ' ') for error in errors[:3])
        with Path(destination).open('a', encoding='utf-8') as handle:
            handle.write('\n\n'.join(lines) + '\n')
    return measured


if __name__ == '__main__':
    config = audit_config()
    folder = run(config, OUTPUT, progress=lambda message: print(message, flush=True))
    state = json.loads((folder / 'run.json').read_text(encoding='utf-8'))
    print('Saved run:', state['id'], '| Status:', state['status'])
    summarize_audit(state)
