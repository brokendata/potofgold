from pathlib import Path
import tempfile
import unittest
from normalize_inputs import normalize_files
import potofgold


class NormalizationTests(unittest.TestCase):
    def setUp(self):
        self.temp=tempfile.TemporaryDirectory()
        self.root=Path(self.temp.name)

    def tearDown(self):
        self.temp.cleanup()

    def normalize(self, data, **options):
        source=self.root/'input.potfile'
        source.write_bytes(data)
        result,audit=normalize_files([source],self.root/'out',**options)
        self.assertEqual(source.read_bytes(),data)
        return (result/audit['sources'][0]['output_path']).read_bytes(), audit

    def test_bom_based_utf16_and_utf32_transcode_copies(self):
        for codec in ('utf-8-sig','utf-16','utf-32'):
            with self.subTest(codec=codec):
                output,audit=self.normalize('h:páss\r\n'.encode(codec))
                self.assertEqual(output,'h:páss\n'.encode())
                self.assertEqual(audit['sources'][0]['output_encoding'],'utf-8')

    def test_preserves_literal_second_bom(self):
        for codec in ('utf-8-sig','utf-16','utf-32'):
            output,_=self.normalize('\ufeffh:pw\n'.encode(codec))
            self.assertEqual(output,b'\xef\xbb\xbfh:pw\n')

    def test_unknown_encoding_preserves_non_utf8_bytes(self):
        output,audit=self.normalize(b'h:\xff\0\r\n')
        self.assertEqual(output,b'h:\xff\0\n')
        self.assertEqual(audit['sources'][0]['output_encoding'],'bytes')

    def test_explicit_single_byte_conversion_and_crlf_output(self):
        output,_=self.normalize('h:páss\n'.encode('cp1252'),encoding='cp1252',endings='crlf')
        self.assertEqual(output,'h:páss\r\n'.encode())

    def test_cr_only_conversion_requires_explicit_opt_in(self):
        output,_=self.normalize(b'h:one\rh:two\r')
        self.assertEqual(output,b'h:one\rh:two\r')
        output,_=self.normalize(b'h:one\rh:two\r',cr_is_newline=True)
        self.assertEqual(output,b'h:one\nh:two\n')

    def test_chunk_boundary_preserves_crlf_counts_and_trailing_cr(self):
        data=b'a'*65535+b'\r\nb\r'
        output,audit=self.normalize(data)
        self.assertEqual(output,b'a'*65535+b'\nb\r')
        self.assertEqual(audit['sources'][0]['crlf_sequences'],1)
        self.assertEqual(audit['sources'][0]['bare_cr_bytes_or_characters'],1)

    def test_bad_declared_encoding_publishes_no_run(self):
        source=self.root/'bad.pot'
        source.write_bytes(b'h:\xff\n')
        with self.assertRaises(UnicodeError):
            normalize_files([source],self.root/'out',encoding='utf-8')
        self.assertEqual(list((self.root/'out').iterdir()),[])

    def test_conflicting_bom_and_explicit_codec_rejected(self):
        with self.assertRaises(ValueError):
            self.normalize('h:pw'.encode('utf-16'),encoding='latin-1')

    def test_merge_rejects_utf16_even_when_quarantine_enabled(self):
        source=self.root/'utf16.potfile'
        source.write_bytes('h:pw\n'.encode('utf-16'))
        with self.assertRaisesRegex(ValueError,'BOM detected'):
            potofgold.build([source],self.root/'out')
        self.assertEqual(list((self.root/'out').iterdir()),[])
