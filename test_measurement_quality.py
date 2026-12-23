import json
import math
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch
from contextlib import redirect_stdout
from io import StringIO

from cloud_audit import measurements_ready, summarize_audit
from engine import METRICS


def state():
    return {'id': 'audit', 'status': 'Complete', 'samples': [{'URL': 'https://example.com/a'}],
            'config': {'strategies': ['mobile', 'desktop']}, 'errors': [],
            'results': [dict({metric: 1 for metric in METRICS}, Status='OK', Error='') for _ in range(2)]}


class MeasurementQualityTests(unittest.TestCase):
    def test_all_requested_devices_need_complete_lab_results(self):
        audit = state()
        self.assertTrue(measurements_ready(audit))
        audit['results'].pop()
        self.assertFalse(measurements_ready(audit))
        self.assertFalse(measurements_ready({'status': 'Complete', 'results': []}))

    def test_missing_or_invalid_lab_values_cannot_pass_publication(self):
        for value in (None, 'N/A', math.nan, math.inf, True):
            with self.subTest(value=value):
                audit = state()
                audit['results'][0]['Performance'] = value
                self.assertFalse(measurements_ready(audit))
        for status in ('Partial', 'Failed'):
            audit = state()
            audit['status'] = status
            self.assertFalse(measurements_ready(audit))
        audit = state()
        audit['errors'] = [{'Error': 'Feed fetch failed'}]
        self.assertFalse(measurements_ready(audit))

    def test_google_field_data_absence_does_not_invalidate_complete_lab_data(self):
        audit = state()
        for row in audit['results']:
            row.update({metric: None for metric in METRICS[:5]})
        self.assertTrue(measurements_ready(audit))

    def test_workflow_receives_failed_quality_even_when_partial_field_data_exists(self):
        audit = state()
        audit['status'] = 'Partial'
        audit['results'][0]['Performance'] = None
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'outputs'
            with patch.dict('os.environ', {'GITHUB_OUTPUT': str(output), 'GITHUB_STEP_SUMMARY': ''}), redirect_stdout(StringIO()):
                summarize_audit(audit)
            values = dict(line.split('=', 1) for line in output.read_text().splitlines())
            self.assertEqual(values['measurements_ready'], 'false')
            self.assertEqual(values['measurement_status'], 'Partial')
            self.assertEqual(values['measured_checks'], '2')
            self.assertEqual(values['total_checks'], '2')
            self.assertEqual(values['complete_checks'], '1')
            self.assertEqual(values['publishable'], 'true')

    def test_run_without_any_complete_check_is_not_published(self):
        audit = state()
        audit['status'] = 'Failed'
        for row in audit['results']:
            row['Status'] = 'Error'
            row['Performance'] = None
        with tempfile.TemporaryDirectory() as tmp:
            output = Path(tmp) / 'outputs'
            with patch.dict('os.environ', {'GITHUB_OUTPUT': str(output), 'GITHUB_STEP_SUMMARY': ''}), redirect_stdout(StringIO()):
                summarize_audit(audit)
            values = dict(line.split('=', 1) for line in output.read_text().splitlines())
            self.assertEqual(values['complete_checks'], '0')
            self.assertEqual(values['publishable'], 'false')
