import contextlib
import io
import os
from pathlib import Path
import tempfile
import unittest
from unittest.mock import patch

import potofgold
from normalize_inputs import normalize_files
from terminal_ui import TerminalUI


class TTY(io.StringIO):
    def isatty(self):
        return True


class TerminalTests(unittest.TestCase):
    def test_banner_version_and_no_banner(self):
        for disabled in (False, True):
            stream = TTY()
            ui = TerminalUI(no_banner=disabled, no_colour=True, stream=stream)
            ui.banner('1.0')
            self.assertEqual('pot of gold  v1.0' in stream.getvalue(), not disabled)
            self.assertNotIn('\x1b', stream.getvalue())

    def test_colour_opt_out_and_no_color_environment(self):
        for flag, env in ((True, {}), (False, {'NO_COLOR': '1'}), (False, {'TERM': 'dumb'})):
            with self.subTest(flag=flag, env=env), patch('terminal_ui.enable_ansi', return_value=True):
                stream = TTY()
                ui = TerminalUI(no_colour=flag, stream=stream, environ=env)
                ui.banner('1.0')
                ui.update({'phase': 'read', 'completed': 1, 'total': 2})
                ui.done('Complete')
                self.assertNotIn('\x1b', stream.getvalue())

    def test_redirected_output_is_plain_and_phase_only(self):
        stream = io.StringIO()
        ui = TerminalUI(stream=stream)
        ui.banner('1.0')
        for value in range(3):
            ui.update({'phase': 'read', 'label': 'Reading files', 'completed': value, 'total': 2})
        ui.done('Complete')
        self.assertEqual(stream.getvalue(), '[.] Reading files\n[+] Complete\n')

    def test_terminal_controls_in_labels_are_neutralized(self):
        stream = TTY()
        ui = TerminalUI(no_colour=True, stream=stream, environ={})
        ui.update({'phase': 'read', 'label': '\x1b[2Jbad\nname', 'completed': 1, 'total': 1})
        ui.error('bad\x1b[31m\nerror')
        self.assertNotIn('\x1b', stream.getvalue())
        self.assertIn('bad?name', stream.getvalue())
        self.assertIn('100.0%', stream.getvalue())

    def test_build_progress_counts_original_bytes_and_finishes_in_order(self):
        sample = Path(potofgold.__file__).resolve().parent/'sample'
        files = potofgold.discover([str(sample)])
        events = []
        with tempfile.TemporaryDirectory() as folder:
            potofgold.build(files, Path(folder), dialect='hashcat', on_progress=events.append)
        reads = [event for event in events if event['phase'] == 'read']
        total = sum(path.stat().st_size for path in files)
        self.assertEqual(reads[0]['completed'], 0)
        self.assertEqual(reads[-1]['completed'], total)
        self.assertEqual(reads[-1]['total'], total)
        self.assertEqual(reads[-1]['records'], 7)
        self.assertEqual([event['completed'] for event in reads], sorted(event['completed'] for event in reads))
        self.assertEqual([event['phase'] for event in events][-4:], ['analyse', 'write', 'verify', 'publish'])

    def test_normalization_progress_counts_files(self):
        events = []
        with tempfile.TemporaryDirectory() as folder:
            root = Path(folder)
            source = root/'example.pot'
            source.write_bytes('h:Demo\r\n'.encode('utf-16'))
            normalize_files([source], root/'out', on_progress=events.append)
        self.assertEqual(events[0]['completed'], 0)
        self.assertEqual(events[1]['completed'], 1)
        self.assertEqual(events[1]['total'], 1)
        self.assertEqual(events[-1]['phase'], 'publish')

    def test_cli_flags_leave_exports_identical(self):
        sample = Path(potofgold.__file__).resolve().parent/'sample'
        with tempfile.TemporaryDirectory() as folder:
            exports = []
            for flag in ('--no-colour', '--no-color'):
                stderr, stdout = TTY(), io.StringIO()
                target = Path(folder)/flag
                with contextlib.redirect_stderr(stderr), contextlib.redirect_stdout(stdout):
                    self.assertEqual(potofgold.main([str(sample), '--format', 'hashcat', '--no-banner', flag, '-o', str(target)]), 0)
                self.assertNotIn('pot of gold', stderr.getvalue())
                self.assertNotIn('\x1b', stderr.getvalue()+stdout.getvalue())
                self.assertIn(f'potofgold {potofgold.VERSION}:', stdout.getvalue())
                run = next(target.glob('results-*'))
                exports.append([(run/name).read_bytes() for name in ('merged.potfile', 'passwords.txt', 'passwords.hex.txt')])
            self.assertEqual(exports[0], exports[1])

    def test_version_is_single_line_without_artwork(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out), self.assertRaises(SystemExit) as result:
            potofgold.main(['--version'])
        self.assertEqual(result.exception.code, 0)
        self.assertEqual(out.getvalue(), f'potofgold {potofgold.VERSION}\n')
