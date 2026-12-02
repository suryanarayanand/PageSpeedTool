import json
from pathlib import Path
import tarfile
import tempfile
import unittest
from unittest.mock import patch

from cloudflare_publish import MAX_FILE_BYTES, append_summary, prepare_site
from progressive_report import update_progressive
from publish_static import publish_site
from test_progressive import saved_run


class CloudflarePublishTests(unittest.TestCase):
    def test_pages_artifact_keeps_report_links_and_opens_progressive_report_at_root(self):
        with tempfile.TemporaryDirectory() as tmp:
            root = Path(tmp)
            output, site = root / 'reports', root / 'site'
            update_progressive(saved_run('sample', '2026-11-30T03:30:00+00:00'), output)
            publish_site(site, output, 'owner/PageSpeedTool')
            originals = {p.relative_to(site): p.read_bytes() for p in site.rglob('*') if p.is_file()}
            archive = root / 'artifact.tar'
            # upload-pages-artifact excludes hidden files, including our marker.
            with tarfile.open(archive, 'w') as handle:
                for relative in originals:
                    if not any(part.startswith('.') for part in relative.parts):
                        handle.add(site / relative, arcname=str(relative))
            extracted = root / 'downloaded'
            extracted.mkdir()
            with tarfile.open(archive) as handle:
                options = {'filter': 'data'} if hasattr(tarfile, 'data_filter') else {}
                handle.extractall(extracted, **options)  # This test created the archive from its own fixture files.
            self.assertFalse((extracted / '.pagespeed-site').exists())
            stats = prepare_site(extracted, pages_artifact=True)
            self.assertLess(stats['largest_file_bytes'], MAX_FILE_BYTES)
            self.assertEqual((extracted / '_redirects').read_text(), '/ /progressive/report.html 302\n')
            for relative, content in originals.items():
                if not any(part.startswith('.') for part in relative.parts):
                    self.assertEqual((extracted / relative).read_bytes(), content)
            config = json.loads(Path('wrangler.jsonc').read_text())
            self.assertNotIn('main', config)  # The deployment serves assets without a Worker script.
            self.assertEqual(config['assets']['html_handling'], 'none')
            self.assertTrue((extracted / 'index.html').is_file())
            self.assertTrue((extracted / 'progressive/report.xlsx').is_file())

    def test_preparation_rejects_unrelated_folders_and_free_limit_overruns_before_writing(self):
        with tempfile.TemporaryDirectory() as tmp:
            site = Path(tmp)
            (site / 'user.txt').write_text('keep')
            with self.assertRaisesRegex(ValueError, 'generated'):
                prepare_site(site)
            (site / '.pagespeed-site').touch()
            for name in ('index.html', 'progressive/report.html', 'progressive/report.xlsx', 'data/summary.json'):
                path = site / name
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text('fixture')
            with (site / 'large.xlsx').open('wb') as handle:
                handle.truncate(MAX_FILE_BYTES + 1)
            with self.assertRaisesRegex(ValueError, '25 MiB'):
                prepare_site(site)
            self.assertFalse((site / '_redirects').exists())
            (site / 'large.xlsx').unlink()
            with patch('cloudflare_publish.MAX_FILES', 1), self.assertRaisesRegex(ValueError, '20,000'):
                prepare_site(site)
            self.assertFalse((site / '_redirects').exists())
            self.assertEqual((site / 'user.txt').read_text(), 'keep')

    def test_summary_links_use_the_returned_cloudflare_host_and_reject_unsafe_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / 'summary.md'
            base = append_summary('https://pagespeed-reports.example.workers.dev', path)
            self.assertEqual(base, 'https://pagespeed-reports.example.workers.dev/')
            text = path.read_text()
            for target in ('progressive/report.html', 'progressive/report.xlsx', 'index.html'):
                self.assertIn(base + target, text)
            for url in ('', 'http://example.workers.dev', 'https://example.com',
                        'https://secret@example.workers.dev', 'https://example.workers.dev/?token=secret'):
                with self.subTest(url=url), self.assertRaises(ValueError):
                    append_summary(url, path)
            self.assertEqual(path.read_text(), text)


if __name__ == '__main__':
    unittest.main()
