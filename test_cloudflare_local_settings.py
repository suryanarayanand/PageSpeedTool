from contextlib import redirect_stdout
from io import StringIO
from pathlib import Path
import tempfile
import unittest

from publish_cloudflare_local import read_settings


class CloudflareLocalSettingsTests(unittest.TestCase):
    def test_settings_are_parsed_as_data_without_printing_credentials(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'settings.txt'
            token = 'fixture_$(do-not-run)_`literal`'
            path.write_text('# Local settings\nCLOUDFLARE_API_TOKEN=' + token + '\n'
                            'CLOUDFLARE_ACCOUNT_ID=' + 'a' * 32 + '\n')
            captured = StringIO()
            with redirect_stdout(captured):
                values = read_settings(path)
            self.assertEqual(values['CLOUDFLARE_API_TOKEN'], token)
            self.assertEqual(captured.getvalue(), '')

    def test_invalid_settings_errors_never_include_the_token(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'settings.txt'
            for content in ('CLOUDFLARE_API_TOKEN=\n',
                            'CLOUDFLARE_API_TOKEN=private-token\nCLOUDFLARE_ACCOUNT_ID=invalid',
                            'CLOUDFLARE_API_TOKEN=private-token\nCLOUDFLARE_API_TOKEN=private-token',
                            'CLOUDFLARE_API_TOKEN="private-token'):
                path.write_text(content)
                with self.subTest(content=content), self.assertRaises(ValueError) as raised:
                    read_settings(path)
                self.assertNotIn('private-token', str(raised.exception))


if __name__ == '__main__':
    unittest.main()
