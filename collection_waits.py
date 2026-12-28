"""Bounded loading waits shared by local and scheduled PageSpeed audits."""
import json
from pathlib import Path
import time

ROOT = Path(__file__).resolve().parent
DEFAULTS = {
    'navigation_seconds': 120,
    'results_screen_seconds': 120,
    'minimum_loading_seconds': 120,
    # Slow articles can need several minutes before Lighthouse finishes;
    # allow up to 10 minutes per device (including the loading pause).
    'mobile_results_seconds': 600,
    'desktop_results_seconds': 600,
    'poll_seconds': 5,
    # PageSpeed API: per-attempt deadline, attempts per check, and the pause
    # before a retry for each device.
    'api_request_seconds': 900,
    'api_attempts': 2,
    # Articles tried per sampled slot when Google cannot complete one.
    'api_max_articles': 3,
    'api_retry_pause_mobile_seconds': 300,
    'api_retry_pause_desktop_seconds': 480,
}


def load_wait_settings():
    path = ROOT / 'collection_waits.json'
    settings = dict(DEFAULTS)
    if path.is_file():
        values = json.loads(path.read_text(encoding='utf-8'))
        if not isinstance(values, dict) or set(values) - set(DEFAULTS):
            raise ValueError('collection_waits.json contains unsupported settings')
        settings.update(values)
    for key, value in settings.items():
        if type(value) is not int or not 1 <= value <= 900:
            raise ValueError(key + ' must be a whole number from 1 to 900 seconds')
    if settings['minimum_loading_seconds'] >= min(settings['mobile_results_seconds'], settings['desktop_results_seconds']):
        raise ValueError('The minimum loading pause must be shorter than both result time limits')
    return settings


def wait_for_measurements(page, device, predicate, settings, progress=None):
    """Pause first, then poll only the selected device until ready or its deadline.

    A terminal Lighthouse error also ends the wait: waiting longer cannot supply
    that completed job's missing values. A timeout returns None so the existing
    collector can retain genuine partial measurements.
    """
    from playwright.sync_api import TimeoutError as BrowserTimeout

    if device not in {'mobile', 'desktop'}:
        raise ValueError('Device must be mobile or desktop')
    limit = settings[device + '_results_seconds']
    minimum = settings['minimum_loading_seconds']
    started = time.monotonic()
    deadline = started + limit

    def note(message):
        if progress:
            progress(message)

    note(f'Loading {device}: pause {minimum}s; allow up to {limit}s for results')
    page.wait_for_timeout(minimum * 1000)
    next_note = time.monotonic()
    while True:
        remaining = deadline - time.monotonic()
        if remaining <= 0:
            note(f'{device} loading limit reached ({limit}s); preserving available data')
            return None
        try:
            ready = page.wait_for_function(predicate, arg=device, polling=500,
                                           timeout=max(1, int(min(settings['poll_seconds'], remaining) * 1000)))
            return ready.json_value()
        except BrowserTimeout:
            # Keep Playwright's event loop active and refresh diagnostic evidence.
            if time.monotonic() >= next_note:
                note(f'Waiting for {device} results: {int(time.monotonic() - started)}/{limit}s')
                next_note = time.monotonic() + 15
