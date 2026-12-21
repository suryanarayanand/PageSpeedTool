import tempfile
import unittest

from engine import METRICS
from progressive_report import (cumulative_workbook, history_root,
                                latest_complete_measurements, update_progressive)
from test_progressive import saved_run


def complete_run(identifier, started, score):
    state = saved_run(identifier, started, score=score)
    state['message'] = 'Collected locally on Mac; imported into online history.'
    for row in state['results']:
        row.update({metric: 1 for metric in METRICS})
        row['Performance'] = score
    return state


class LatestMeasurementTests(unittest.TestCase):
    def test_failed_latest_attempt_keeps_original_good_rows_and_remains_visible(self):
        good = complete_run('good', '2026-12-21T07:00:00+00:00', 91)
        failed = saved_run('failed', '2026-12-21T09:00:00+00:00', failed=True)
        selected = latest_complete_measurements([failed, good])
        self.assertEqual([state['id'] for state, row in selected], ['good', 'good'])
        book = cumulative_workbook([good, failed])
        self.assertEqual(book.active.title, 'Latest Measurements')
        self.assertEqual(book.sheetnames[:6], ['BenchMark', 'TH', 'BL', 'FL', 'SS', 'URL'])
        sheet = book['Latest Measurements']
        headers = [cell.value for cell in sheet[1]]
        self.assertEqual(sheet.cell(2, headers.index('Performance') + 1).value, 91)
        self.assertEqual(sheet.cell(2, 4).value, 'Local Mac import')
        self.assertEqual(book['TH']['G5'].value, 'N/A')
        self.assertEqual(book['Runs']['C3'].value, 'Failed')
        book.close()
        with tempfile.TemporaryDirectory() as tmp:
            update_progressive(good, tmp)
            update_progressive(failed, tmp)
            html = (history_root(tmp) / 'report.html').read_text(encoding='utf-8')
            self.assertIn('Latest complete measurements', html)
            self.assertIn('Most recent attempt: Failed', html)

    def test_values_are_never_combined_across_attempts(self):
        earlier = complete_run('earlier', '2026-12-21T07:00:00+00:00', 91)
        newer = complete_run('newer', '2026-12-21T08:00:00+00:00', 50)
        newer['results'][0]['INP (ms)'] = None
        selected = {row['Device']: (state, row) for state, row in latest_complete_measurements([earlier, newer])}
        self.assertEqual(selected['mobile'][0]['id'], 'earlier')
        self.assertEqual(selected['mobile'][1]['Performance'], 91)
        self.assertEqual(selected['desktop'][0]['id'], 'newer')
        self.assertEqual(selected['desktop'][1]['Performance'], 50)

    def test_previous_day_is_not_presented_as_current_day_data(self):
        yesterday = complete_run('yesterday', '2026-12-20T07:00:00+00:00', 91)
        today = saved_run('today', '2026-12-21T09:00:00+00:00', failed=True)
        self.assertEqual(latest_complete_measurements([yesterday, today]), [])
