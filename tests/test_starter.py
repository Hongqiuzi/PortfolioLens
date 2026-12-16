import csv
import tempfile
import unittest
from pathlib import Path
from scripts.audit import audit
from scripts.rank import rank


class StarterTests(unittest.TestCase):
    def test_ranking(self):
        out = rank('Apple iPhone', ['Coffee shop expands', 'Apple launches iPhone'])
        self.assertEqual(out[0][0], 'Apple launches iPhone')
        self.assertGreater(out[0][1], out[1][1])

    def test_empty(self):
        self.assertEqual(rank('Apple', []), [])
        with self.assertRaises(ValueError):
            rank('', ['Apple'])

    def test_audit(self):
        with tempfile.TemporaryDirectory() as d:
            path = Path(d)/'fixture.csv'
            with path.open('w', newline='', encoding='utf-8') as f:
                w = csv.writer(f)
                w.writerow(['SID','Sentence','URL','Entity','Ticker','Entity Type'])
                w.writerow(['1','Example','https://example.com/a','Company','CO','Explicit'])
                w.writerow(['2','Example','https://example.com/a','Company','CO','Implicit'])
            result = audit(path)
            self.assertEqual(result['rows'], 2)
            self.assertEqual(result['duplicate_sentence_rows'], 1)
            self.assertEqual(result['unique_urls'], 1)
            self.assertEqual(result['entity_types'], {'Explicit':1,'Implicit':1})


class LauncherStaticTests(unittest.TestCase):
    """Guard the command graph without implying Windows execution coverage."""

    def test_windows_launcher_defaults_to_rules_and_starts_the_server_once(self):
        raw = (Path(__file__).resolve().parents[1] / 'Start_PortfolioLens.cmd').read_bytes()
        self.assertNotIn(b'\n', raw.replace(b'\r\n', b''))
        script = raw.decode('ascii').replace('\r\n', '\n')
        setup, remainder = script.split('\n:setup\n', 1)
        model_setup, remainder = remainder.split('\n:sync_base\n', 1)
        base_setup, remainder = remainder.split('\n:launch\n', 1)
        app, messages = remainder.split('\n:incomplete\n', 1)

        default, options = setup.split('set "PL_MODE_FLAG=--rules-only"', 1)
        self.assertNotIn('--with-bge', default)
        self.assertIn('if "%~1"=="" goto :bootstrap', options)
        self.assertIn('if /i "%~1"=="--rules-only" goto :bootstrap', options)
        self.assertIn('if /i not "%~1"=="--with-bge" goto :usage\nset "PL_MODE_FLAG=--with-bge"', options)
        self.assertIn('if not "%PL_MODE_FLAG%"=="--with-bge" goto :sync_base', model_setup)
        self.assertIn('sync --locked --inexact --python 3.12 --extra experiment', model_setup)
        self.assertIn('if "%ERRORLEVEL%"=="0" goto :launch', model_setup)
        self.assertIn('set "PL_MODE_FLAG=--rules-only"', base_setup)
        self.assertIn('sync --locked --inexact --python 3.12\n', base_setup)
        self.assertIn('if not "%ERRORLEVEL%"=="0" goto :deps_failed', base_setup)
        self.assertIn('run --no-sync --python 3.12 python -m scripts.app --open-browser %PL_MODE_FLAG%', app)
        self.assertIn('if not "%ERRORLEVEL%"=="0" goto :app_failed', app)
        self.assertEqual(script.count('python -m scripts.app'), 1)
        self.assertIn('uv-0.13.13-py3-none-win_amd64.whl', messages)
        self.assertNotIn('Get-FileHash', messages)
        self.assertNotIn('Expand-Archive', messages)
        steps = [
            '[Security.Cryptography.SHA256]::Create()',
            '$sha.ComputeHash($stream)',
            "if ($digest -ne '1ea07f3b99c765389a9373b132d221da89fe592571a10c561a7f0571c5a2292f')",
            "throw 'uv download checksum mismatch'",
            '[IO.Compression.ZipFile]::ExtractToDirectory($zip,$expanded)',
            'Copy-Item -LiteralPath',
        ]
        positions = [messages.index(step) for step in steps]
        self.assertEqual(positions, sorted(positions))


if __name__ == '__main__':
    unittest.main()
