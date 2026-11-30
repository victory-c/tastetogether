import os
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from scripts.setup_qloo import main, save_key


class SetupQlooTests(unittest.TestCase):
    def setUp(self):
        self.directory = tempfile.TemporaryDirectory()
        self.addCleanup(self.directory.cleanup)
        self.path = Path(self.directory.name) / '.env.local'

    def test_preserves_multiline_values_and_assignment_like_contents(self):
        for quote in ('"', "'"):
            with self.subTest(quote=quote):
                original = (
                    f'OTHER={quote}first line\n'
                    'QLOO_API_KEY=part of another value\n'
                    'export QLOO_API_URL=also part of that value\n'
                    f'last line{quote} # keep this comment\n'
                )
                self.path.write_text(original + 'QLOO_API_KEY=old\n')
                save_key(self.path, 'test-key')
                self.assertEqual(self.path.read_text(), original +
                                 'QLOO_API_KEY="test-key"\n'
                                 'QLOO_API_URL="https://hackathon.api.qloo.com"\n')

    def test_replaces_entire_multiline_qloo_values_and_duplicates(self):
        self.path.write_text('QLOO_API_KEY="old\ncontinuation"\n'
                             "export QLOO_API_URL='old\nurl'\n"
                             'QLOO_API_KEY=duplicate\nOTHER=keep\n')
        save_key(self.path, 'test-key')
        self.assertEqual(self.path.read_text(), 'OTHER=keep\n'
                         'QLOO_API_KEY="test-key"\n'
                         'QLOO_API_URL="https://hackathon.api.qloo.com"\n')

    def test_preserves_escaped_quotes_comments_and_crlf(self):
        original = b'# comment with "\r\nOTHER="a\\"b\r\nQLOO_API_KEY=keep"\r\nEMPTY=\r\n'
        self.path.write_bytes(original)
        save_key(self.path, 'test-key')
        self.assertTrue(self.path.read_bytes().startswith(original))

    def test_adds_separator_after_missing_final_newline(self):
        self.path.write_text('OTHER=keep')
        save_key(self.path, 'test-key')
        self.assertTrue(self.path.read_text().startswith('OTHER=keep\nQLOO_API_KEY='))

    def test_invalid_configuration_is_unchanged(self):
        for original in ('OTHER="unterminated\nQLOO_API_KEY=old\n',
                         'OTHER="closed" unexpected\n', 'unsupported syntax\n'):
            with self.subTest(original=original):
                self.path.write_text(original)
                with self.assertRaises(ValueError):
                    save_key(self.path, 'test-key')
                self.assertEqual(self.path.read_text(), original)
                self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_invalid_key_is_rejected_without_writing(self):
        self.path.write_text('OTHER=keep\n')
        for key in ('', 'invalid\nkey', 'invalid\x7fkey'):
            with self.subTest(key=key), self.assertRaises(ValueError):
                save_key(self.path, key)
        self.assertEqual(self.path.read_text(), 'OTHER=keep\n')

    def test_creates_private_file(self):
        save_key(self.path, 'test-key')
        self.assertEqual(self.path.stat().st_mode & 0o777, 0o600)

    def test_rejects_symlink(self):
        target = self.path.parent / 'target'
        target.write_text('unchanged')
        self.path.symlink_to(target)
        with self.assertRaises(ValueError):
            save_key(self.path, 'test-key')
        self.assertEqual(target.read_text(), 'unchanged')

    def test_cancelled_prompt_does_not_write(self):
        for error in (EOFError, KeyboardInterrupt):
            with patch.dict(os.environ, QLOO_ENV_FILE=str(self.path)), \
                    patch('getpass.getpass', side_effect=error), \
                    self.assertRaises(SystemExit):
                main()
        self.assertFalse(self.path.exists())

    def test_failed_replacement_preserves_original_and_cleans_up(self):
        self.path.write_text('OTHER=keep\n')
        with patch('os.replace', side_effect=OSError('simulated failure')), \
                self.assertRaises(OSError):
            save_key(self.path, 'test-key')
        self.assertEqual(self.path.read_text(), 'OTHER=keep\n')
        self.assertEqual(list(self.path.parent.iterdir()), [self.path])

    def test_shell_wrapper_from_another_directory(self):
        # A copied project and fake Python executable keep real credentials untouched.
        project = self.path.parent / 'project with spaces'
        scripts = project / 'scripts'
        scripts.mkdir(parents=True)
        wrapper = Path(__file__).resolve().parents[1] / 'scripts/setup-qloo.sh'
        (scripts / wrapper.name).write_bytes(wrapper.read_bytes())
        bin_dir = self.path.parent / 'bin'
        bin_dir.mkdir()
        python = bin_dir / 'python3'
        python.write_text('#!/bin/bash\nprintf "%s\\n" "$QLOO_ENV_FILE" "$1"\n')
        python.chmod(0o700)
        result = subprocess.run(['bash', str(scripts / wrapper.name)], cwd='/',
                                env=dict(os.environ, PATH=str(bin_dir) + ':' + os.environ['PATH']),
                                capture_output=True, text=True, check=True)
        self.assertEqual(result.stdout.splitlines(),
                         [str(project / '.env.local'), str(scripts / 'setup_qloo.py')])


if __name__ == '__main__':
    unittest.main()
