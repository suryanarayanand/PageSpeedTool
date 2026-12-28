import unittest
from unittest.mock import Mock, patch

from playwright.sync_api import Error as BrowserError, TimeoutError as BrowserTimeout

from collection_waits import DEFAULTS, wait_for_measurements


class LoadingWaitTests(unittest.TestCase):
    def make_page(self, outcomes):
        clock = [0.0]
        page = Mock()
        page.wait_for_timeout.side_effect = lambda milliseconds: clock.__setitem__(0, clock[0] + milliseconds / 1000)
        remaining = iter(outcomes)

        def wait(*args, **kwargs):
            outcome = next(remaining, 'timeout')
            if outcome == 'timeout':
                clock[0] += kwargs['timeout'] / 1000
                raise BrowserTimeout('Still loading')
            if isinstance(outcome, Exception):
                raise outcome
            return Mock(json_value=Mock(return_value=outcome))

        page.wait_for_function.side_effect = wait
        return page, clock

    def test_waits_initially_then_accepts_late_complete_result(self):
        result = {'scores': {'Performance': 80}, 'terminal_errors': []}
        page, clock = self.make_page(['timeout', 'timeout', result])
        with patch('collection_waits.time.monotonic', side_effect=lambda: clock[0]):
            self.assertEqual(wait_for_measurements(page, 'mobile', 'predicate', DEFAULTS), result)
        self.assertEqual(clock[0], 130)
        page.wait_for_timeout.assert_called_once_with(120000)
        self.assertTrue(all(call.kwargs['arg'] == 'mobile' for call in page.wait_for_function.call_args_list))

    def test_deadline_is_ten_minutes_for_each_device_and_never_unbounded(self):
        for device, expected in [('mobile', 600), ('desktop', 600)]:
            with self.subTest(device=device):
                page, clock = self.make_page([])
                notes = []
                with patch('collection_waits.time.monotonic', side_effect=lambda: clock[0]):
                    self.assertIsNone(wait_for_measurements(page, device, 'predicate', DEFAULTS, notes.append))
                self.assertEqual(clock[0], expected)
                self.assertIn('preserving available data', notes[-1])

    def test_terminal_lighthouse_result_does_not_wait_until_deadline(self):
        result = {'scores': {'Performance': None}, 'terminal_errors': ['Performance']}
        page, clock = self.make_page([result])
        with patch('collection_waits.time.monotonic', side_effect=lambda: clock[0]):
            self.assertEqual(wait_for_measurements(page, 'desktop', 'predicate', DEFAULTS), result)
        self.assertEqual(clock[0], 120)

    def test_browser_failure_is_not_swallowed_as_loading(self):
        page, clock = self.make_page([BrowserError('Page closed')])
        with patch('collection_waits.time.monotonic', side_effect=lambda: clock[0]):
            with self.assertRaises(BrowserError):
                wait_for_measurements(page, 'mobile', 'predicate', DEFAULTS)


if __name__ == '__main__':
    unittest.main()
