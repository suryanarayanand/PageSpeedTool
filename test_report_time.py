from datetime import datetime
import json
from pathlib import Path
import tempfile
import unittest

from openpyxl import load_workbook

import engine
from progressive_report import history_root, rebuild_progressive, update_progressive
from report_time import excel_time
from test_progressive import saved_run


class ReportTimeTests(unittest.TestCase):
    def test_individual_html_and_excel_show_actual_run_time_for_all_four_publications(self):
        state = saved_run('morning', '2026-11-30T03:30:17Z', sites=('TH', 'BL', 'FL', 'SS'))
        state['finished'] = '2026-11-30T03:42:44+00:00'
        original = json.dumps(state, sort_keys=True)
        expected = datetime(2026, 11, 30, 9, 0, 17)
        with tempfile.TemporaryDirectory() as tmp:
            folder = Path(tmp)
            engine.write_reports(state, folder)
            book = load_workbook(folder / 'report.xlsx')
            for site in ('TH', 'BL', 'FL', 'SS'):
                self.assertEqual(book[site]['A1'].value, 'Date & time (IST)')
                self.assertEqual(book[site]['A4'].value, expected)
                self.assertIn('hh:mm:ss AM/PM', book[site]['A4'].number_format)
                self.assertEqual(book[site]['G4'].value, 90)
                self.assertEqual(book[site]['U4'].value, 90)
            for name in ('URL', 'URLs'):
                self.assertEqual(book[name]['A1'].value, 'Date & time (IST)')
                self.assertEqual(book[name]['A2'].value, expected)
            self.assertEqual(book['TH']['A4'].hyperlink.target, "#'URL'!B2")
            book.close()
            page = (folder / 'report.html').read_text(encoding='utf-8')
            self.assertIn('Run started: 30-Nov-2026 / 09:00:17 AM IST', page)
            self.assertIn('Run finished: 30-Nov-2026 / 09:12:44 AM IST', page)
            self.assertIn('30-Nov-2026 / 09:00:17 AM IST</td>', page)
            self.assertEqual(json.loads((folder / 'report_layout.json').read_text())['version'], engine.REPORT_LAYOUT_VERSION)
        self.assertEqual(json.dumps(state, sort_keys=True), original)

    def test_same_day_runs_have_distinct_times_and_keep_daily_averages_and_archived_data(self):
        morning = saved_run('morning', '2026-11-30T03:30:00+00:00')
        evening = saved_run('evening', '2026-11-30T12:30:00+00:00', score=50)
        failed = saved_run('failed', '2026-11-30T18:00:00+00:00', failed=True)
        failed['samples'] = []
        failed['results'] = []
        failed['errors'] = [{'Publication': 'TH', 'Stage': 'RSS', 'Error': 'Feed unavailable'}]
        with tempfile.TemporaryDirectory() as tmp:
            for state in (morning, evening, failed):
                summary = update_progressive(state, tmp)
            self.assertEqual((summary['days'], summary['runs'], summary['checks']), (1, 3, 4))
            history = history_root(tmp)
            snapshots = {path.name: path.read_bytes() for path in (history / 'runs').glob('*.json')}
            rebuild_progressive(tmp)
            self.assertEqual(snapshots, {path.name: path.read_bytes() for path in (history / 'runs').glob('*.json')})
            book = load_workbook(history / 'report.xlsx')
            expected = [datetime(2026, 11, 30, hour, minute) for hour, minute in [(9, 0), (18, 0), (23, 30)]]
            self.assertEqual([book['TH'].cell(row, 1).value for row in (4, 5, 6)], expected)
            for name in ('URL', 'Runs'):
                self.assertEqual([book[name].cell(row, 1).value for row in (2, 3, 4)], expected)
            self.assertEqual(book['TH']['G6'].value, 'N/A')
            self.assertEqual(book['Errors']['A2'].value, expected[-1])
            self.assertEqual(book['Results']['A2'].value, expected[0])
            self.assertEqual(book['Results']['A4'].value, expected[1])
            self.assertEqual(book['Daily Summary'].max_row, 3)
            self.assertEqual([book['Daily Summary'].cell(row, 7).value for row in (2, 3)], [70, 70])
            self.assertEqual(book['Daily Summary']['A1'].value, 'Date')
            self.assertNotIn('h', book['Daily Summary']['A2'].number_format)
            book.close()
            page = (history / 'report.html').read_text(encoding='utf-8')
            for label in ('09:00:00 AM IST', '06:00:00 PM IST', '11:30:00 PM IST'):
                self.assertIn(label, page)

    def test_legacy_and_explicit_offset_timestamps_resolve_to_the_same_india_time(self):
        expected = datetime(2026, 12, 1, 1, 15, 0)
        for saved in ('2026-11-30T19:45:00', '2026-11-30T19:45:00Z',
                      '2026-11-30T19:45:00+00:00', '2026-12-01T01:15:00+05:30'):
            with self.subTest(saved=saved):
                self.assertEqual(excel_time(saved), expected)


if __name__ == '__main__':
    unittest.main()
