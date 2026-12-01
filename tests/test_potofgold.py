import hashlib
import importlib.util
import json
import os
import subprocess
import sys
import tempfile
import unittest
from pathlib import Path

import potofgold


class PotofgoldTests(unittest.TestCase):
    def test_published_perp_sample(self):
        sample = Path(potofgold.__file__).resolve().parent/'sample'
        with tempfile.TemporaryDirectory() as directory:
            files = potofgold.discover([str(sample)])
            self.assertEqual(len(files), 2)
            result, summary = potofgold.build(files, Path(directory), dialect='hashcat')
            self.assertEqual(summary['valid_records'], 7)
            self.assertEqual(summary['duplicate_records'], 2)
            self.assertEqual(summary['unique_entries'], 5)
            self.assertEqual(summary['unique_passwords'], 5)
            self.assertEqual(summary['rejected_records'], 0)
            self.assertEqual(summary['conflicting_hashes'], 0)
            self.assertEqual(summary['utf8_bom_files'], 1)
            self.assertEqual(summary['crlf_lines'], 2)
            self.assertEqual((result/'passwords.txt').read_bytes(), b''.join(
                word+b'\n' for word in sorted((sample/'demo-passwords.txt').read_bytes().splitlines())))

    def test_export_manifest_matches_artifacts_and_boundary_settings(self):
        with tempfile.TemporaryDirectory() as name:
            root = Path(name)
            source = root / 'custom.pot'
            source.write_bytes(b'h|salt|password\nh|salt|password\n')
            result, summary = potofgold.build([source], root/'out', separator=b'|', field=2)
            manifest = json.loads((result/'export.json').read_text())
            self.assertEqual(manifest['schema'], 'potofgold.export.v1')
            self.assertEqual(manifest['separator_hex'], '7c')
            self.assertEqual(manifest['password_field'], 2)
            self.assertEqual(manifest['counts']['unique_entries'], 1)
            self.assertEqual(manifest['counts']['valid_records'], 2)
            for entry in manifest['outputs'].values():
                self.assertEqual(entry['sha256'], hashlib.sha256((result/entry['path']).read_bytes()).hexdigest())

    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.root = Path(self.temp.name)
        self.output = self.root / "output"

    def tearDown(self):
        self.temp.cleanup()

    def file(self, name, data):
        path = self.root / name
        path.parent.mkdir(parents=True, exist_ok=True)
        path.write_bytes(data)
        return path

    def test_colons_spaces_case_and_custom_fields(self):
        self.assertEqual(potofgold.parse_record(b"hash: a:b ", field=1), (b"hash", b" a:b "))
        self.assertEqual(potofgold.parse_record(b"hash:salt:a:b", field=2), (b"hash:salt", b"a:b"))
        self.assertEqual(potofgold.parse_record(b"h|p|w", b"|", field=1), (b"h", b"p|w"))
        for line in (b"missing", b":password", b"h:$HEX[xyz]", b"h:$HEX[a]"):
            with self.assertRaises(ValueError):
                potofgold.parse_record(line)

    def test_merge_dedup_hex_and_source_integrity(self):
        first = self.file("first.pot", b"\xef\xbb\xbfh:Pass\r\nh:pass\nh:Pass\nh:$HEX[50617373]\nh2:Pass\nh3:\n")
        second = self.file("second.potfile.old", b"h:pass\nh4: a:b \n")
        original = {p: p.read_bytes() for p in (first, second)}
        result, summary = potofgold.build([first, second], self.output, field=1)
        self.assertEqual((summary["valid_records"], summary["unique_entries"], summary["duplicate_records"], summary["unique_passwords"]), (8, 6, 2, 4))
        self.assertEqual(summary["conflicting_hashes"], 1)
        self.assertEqual(summary["crlf_lines"], 1)
        self.assertEqual((result / "passwords.txt").read_bytes(), b"\n a:b \nPass\npass\n")
        merged = (result / "merged.potfile").read_bytes().splitlines()
        self.assertEqual(len(merged), 6)
        self.assertEqual(merged, sorted(merged))
        for path in original:
            self.assertEqual(path.read_bytes(), original[path])
        self.assertEqual(summary["sources"][0]["sha256"], hashlib.sha256(original[first]).hexdigest())
        self.assertFalse(list(self.output.glob(".potofgold-*")))
        self.assertEqual(json.loads((result / "summary.json").read_text()), summary)

    def test_binary_and_newline_passwords_are_not_lost(self):
        path = self.file("binary.pot", b"h1:$HEX[ff0041]\nh2:$HEX[610a62]\nh3:$HEX[610d62]\nh4:$HEX[]\nh5:abc\r")
        result, summary = potofgold.build([path], self.output)
        self.assertEqual(summary["unique_passwords"], 5)
        self.assertEqual(summary["newline_passwords_omitted"], 3)
        self.assertEqual((result / "passwords.txt").read_bytes(), b"\n\xff\x00A\n")
        self.assertEqual(set(bytes.fromhex(p) for p in (result / "passwords.hex.txt").read_text().splitlines()),
                         {b"", b"\xff\x00A", b"a\nb", b"a\rb", b"abc\r"})
        self.assertIn(b"h5:$HEX[6162630d]\n", (result / "merged.potfile").read_bytes())

    def test_quarantine_and_strict_failure(self):
        path = self.file("mixed.pot", b"h:good\n\nmissing\nh:$HEX[zz]\n")
        result, summary = potofgold.build([path], self.output)
        self.assertEqual((summary["blank_lines"], summary["rejected_records"], summary["valid_records"]), (1, 2, 1))
        rejected = [json.loads(line) for line in (result / "rejected.jsonl").read_text().splitlines()]
        self.assertEqual([r["line"] for r in rejected], [3, 4])
        self.assertEqual(bytes.fromhex(rejected[0]["record_hex"]), b"missing")
        with self.assertRaisesRegex(ValueError, "mixed.pot:3:"):
            potofgold.build([path], self.output, strict=True)
        self.assertEqual(len(list(self.output.iterdir())), 1)

    def test_no_valid_records_publishes_nothing(self):
        path = self.file("empty.pot", b"\ninvalid\n")
        with self.assertRaises(ValueError):
            potofgold.build([path], self.output)
        self.assertEqual(list(self.output.iterdir()), [])

    def test_discovery_backups_duplicates_and_previous_results(self):
        first = self.file("in/h.potfile.old", b"h:p")
        second = self.file("in/sub/h.pot", b"h:p")
        self.file("in/script.sh", b"ignored")
        self.file("in/results-previous/merged.potfile", b"h:old")
        self.file("in/.potofgold-stage/h.pot", b"h:old")
        self.assertEqual(potofgold.discover([str(self.root / "in"), str(first)]), sorted([first, second]))
        self.assertEqual(potofgold.discover([str(self.root / "in")], False), [first])
        self.assertEqual(potofgold.discover([str(self.root / "in/*.potfile.*")]), [first])
        with self.assertRaises(ValueError):
            potofgold.discover([str(self.root / "missing*")])

    def test_reruns_are_separate(self):
        path = self.file("one.pot", b"h:pwd\n")
        first, _ = potofgold.build([path], self.output)
        second, _ = potofgold.build([path], self.output)
        self.assertNotEqual(first, second)
        self.assertEqual((first / "merged.potfile").read_bytes(), (second / "merged.potfile").read_bytes())

    def test_cli(self):
        path = self.file("with spaces.pot", b"h:pw\n")
        completed = subprocess.run([sys.executable, str(Path(potofgold.__file__)), str(path), "-o", str(self.output)], capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        self.assertEqual(len(list(self.output.glob("results-*"))), 1)

    def test_explicit_wordlists_are_not_parsed_as_potfiles(self):
        pot = self.file("real.pot", b"h:Pass\n")
        words = self.file("words.potfile.sorted", b"Pass\npass\n\n a:b \n$HEX[4142]\n")
        original = words.read_bytes()
        result, summary = potofgold.build([pot, words], self.output, wordlists=[words, words])
        self.assertEqual(summary["valid_records"], 1)
        self.assertEqual(summary["wordlist_records"], 5)
        self.assertEqual(summary["rejected_records"], 0)
        self.assertEqual(summary["unique_passwords"], 5)
        self.assertEqual((result / "merged.potfile").read_bytes(), b"h:Pass\n")
        self.assertIn(b"$HEX[4142]\n", (result / "passwords.txt").read_bytes())
        self.assertEqual(words.read_bytes(), original)
        self.assertEqual(summary["sources"][1]["format"], "plaintext")

    def test_wordlist_only_run(self):
        words = self.file("words.txt", b"hello\nhello\n")
        result, summary = potofgold.build([], self.output, wordlists=[words])
        self.assertEqual(summary["unique_entries"], 0)
        self.assertEqual(summary["unique_passwords"], 1)
        self.assertEqual((result / "merged.potfile").read_bytes(), b"")

    def test_perp_interoperability_when_available(self):
        # Optional sibling-project integration; standalone tests do not require perp.
        perp_path = Path(os.environ["PERP_SCRIPT"]) if "PERP_SCRIPT" in os.environ else Path(potofgold.__file__).resolve().parent.parent / "perp" / "perp.py"
        if not perp_path.is_file():
            self.skipTest("Sibling perp project not present")
        path = self.file("source.pot", b"h:$HEX[50613a7373]\nh2:$HEX[ff41]\nh3:\n")
        result, summary = potofgold.build([path], self.output)
        report_root = self.root/'perp-report'
        completed = subprocess.run([sys.executable, str(perp_path), str(result/'merged.potfile'), '--format', 'potfile', '-o', str(report_root)], capture_output=True, text=True)
        self.assertEqual(completed.returncode, 0, completed.stderr)
        report = json.loads(next(report_root.glob('results-*/summary.json')).read_text())
        self.assertEqual(report['total'], summary['unique_entries'])
        self.assertEqual(report['unique'], summary['unique_passwords'])


if __name__ == "__main__":
    unittest.main()
