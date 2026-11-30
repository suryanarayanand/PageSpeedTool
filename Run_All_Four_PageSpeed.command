#!/bin/bash

project_directory="$(CDPATH= cd -- "$(dirname -- "$0")" && pwd -P)" || exit 1
cd -- "$project_directory" || exit 1
python_executable="$project_directory/.venv/bin/python"

finish() {
    printf '\nPress Return to close this window.'
    read -r
    exit "$1"
}

if [[ ! -x "$python_executable" ]]; then
    printf 'Start the local PageSpeed portal once to install dependencies, then retry.\n' >&2
    finish 1
fi

export PYTHONUNBUFFERED=1
"$python_executable" - <<'PY'
import fcntl
import json
import os
import subprocess

from engine import METRICS, OUTPUT, ROOT, run, validate_config

config = json.loads((ROOT / 'config.json').read_text(encoding='utf-8'))
publications = ['TH', 'BL', 'FL', 'SS']
config['feeds'] = {name: config['feeds'][name] for name in publications}
config['sample_size'] = 1
config['strategies'] = ['mobile', 'desktop']
config['collector'] = os.getenv('PAGESPEED_COLLECTOR') or config['collector']
config = validate_config(config)

OUTPUT.mkdir(parents=True, exist_ok=True)
with (OUTPUT / '.all-four-run.lock').open('a') as run_lock:
    try:
        fcntl.flock(run_lock, fcntl.LOCK_EX | fcntl.LOCK_NB)
    except BlockingIOError:
        raise SystemExit('An all-four audit is already running. Wait for it to finish.')
    for saved in OUTPUT.glob('*/run.json'):
        try:
            state = json.loads(saved.read_text(encoding='utf-8'))
        except (OSError, ValueError):
            continue
        pid = state.get('worker_pid')
        if state.get('status') == 'Running' and isinstance(pid, int) and pid > 0:
            try:
                os.kill(pid, 0)
            except ProcessLookupError:
                continue
            except PermissionError:
                pass
            raise SystemExit('An audit is already running. Wait for it to finish before starting another.')

    print('The Hindu / BusinessLine / Frontline / Sportstar', flush=True)
    print('One article per publication, mobile and desktop: 8 checks.', flush=True)
    print('Collector:', config['collector'], '| Internet is required; GitHub is not needed.', flush=True)
    try:
        folder = run(config, progress=lambda message: print(message, flush=True))
    except KeyboardInterrupt:
        raise SystemExit('\nStopped. Completed checkpoints remain saved; no measurements are invented.')

state = json.loads((folder / 'run.json').read_text(encoding='utf-8'))
measured = sum(any(row.get(metric) is not None for metric in METRICS) for row in state['results'])
print('\nMeasurement status:', state['status'], '| Checks with measurements:', str(measured) + '/8')
if not measured:
    print('No fresh measurements were collected. Open the report for failure details.')
print('HTML report:', folder / 'report.html')
print('Excel report:', folder / 'report.xlsx')
print('Cumulative reports:', OUTPUT.parent / 'history')
subprocess.run(['/usr/bin/open', str(folder / 'report.html')], check=False)
raise SystemExit(0 if state['status'] == 'Complete' else 2)
PY
run_status=$?
if (( run_status != 0 )); then
    printf '\nThe run did not collect a complete set of measurements. Review the details above.\n'
fi
finish "$run_status"
