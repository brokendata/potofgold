"""Synthetic byte-level cases shared with standalone potofgold."""
from pathlib import Path
import tempfile
import unittest
from potfile_io import source_lines, is_potfile


class SourceIOTests(unittest.TestCase):
    def read(self, data):
        with tempfile.TemporaryDirectory() as temporary:
            path = Path(temporary)/'input.txt'
            path.write_bytes(data)
            return list(source_lines(path))

    def test_bom_and_mixed_endings_keep_binary_payloads(self):
        rows = self.read(b'\xef\xbb\xbfh:\xff\0\r\nh:two\nh:three\r')
        self.assertEqual([row[1] for row in rows], [b'h:\xff\0', b'h:two', b'h:three\r'])
        self.assertEqual(rows[0][2], b'\xef\xbb\xbfh:\xff\0\r\n')
        self.assertEqual(rows[0][3]['utf8_bom'], 1)
        self.assertEqual(rows[0][3]['crlf_lines'], 1)
        self.assertEqual(rows[1][3]['lf_lines'], 1)
        self.assertEqual(rows[2][3]['bare_cr_bytes'], 1)

    def test_only_one_utf8_bom_is_metadata(self):
        self.assertEqual(self.read(b'\xef\xbb\xbf\xef\xbb\xbfp\n')[0][1], b'\xef\xbb\xbfp')

    def test_utf16_and_utf32_fail_before_line_parsing(self):
        for codec in ('utf-16', 'utf-16-be', 'utf-32', 'utf-32-be'):
            data = 'h:password\n'.encode(codec)
            if codec.endswith('-be'):
                data = (b'\xfe\xff' if codec=='utf-16-be' else b'\0\0\xfe\xff')+data
            with self.subTest(codec=codec), self.assertRaisesRegex(ValueError, 'BOM detected'):
                self.read(data)

    def test_cr_only_is_not_silently_reinterpreted(self):
        self.assertEqual(self.read(b'one\rtwo\r')[0][1], b'one\rtwo\r')

    def test_backup_name_recognition(self):
        for name in ('a.pot','a.potfile','a.pot.old','a.POTFILE.SORTED'):
            self.assertTrue(is_potfile(name))
        for name in ('potofgold.py','notes.txt','a.potato'):
            self.assertFalse(is_potfile(name))
