#!/usr/bin/env python3
"""potofgold 1.1: merge old potfiles and extract unique password bytes, offline."""
from __future__ import annotations

import argparse
import fnmatch
import glob
import hashlib
import json
import re
import sqlite3
import sys
import tempfile
from datetime import datetime
from pathlib import Path
if __package__:
    from .potfile_parser import PARSER_REVISION, parse_record as parse_pot_record
else:
    from potfile_parser import PARSER_REVISION, parse_record as parse_pot_record
if __package__:
    from .potfile_io import source_lines
else:
    from potfile_io import source_lines
if __package__:
    from .terminal_ui import TerminalUI, safe_text
else:
    from terminal_ui import TerminalUI, safe_text

if __package__:
    from ._version import __version__ as VERSION
else:
    from _version import __version__ as VERSION
PATTERNS = ("*.pot", "*.pot.*", "*.potfile", "*.potfile.*")


def discover(inputs: list[str], recursive: bool = True) -> list[Path]:
    files = set()
    for value in inputs:
        matches = [Path(value)] if Path(value).exists() else [Path(p) for p in glob.glob(value, recursive=recursive)]
        if not matches:
            raise ValueError(f"No matching input: {value}")
        for match in matches:
            if match.is_file():
                files.add(match.resolve())
            elif match.is_dir():
                candidates = match.rglob("*") if recursive else match.glob("*")
                for path in candidates:
                    if not path.is_file() or not any(fnmatch.fnmatchcase(path.name.lower(), p) for p in PATTERNS):
                        continue
                    if any(part.lower().startswith(("results-", ".potofgold-")) or part in {".git", "__pycache__"}
                           for part in path.relative_to(match).parts[:-1]):
                        continue
                    files.add(path.resolve())
    if not files:
        raise ValueError("No potfiles found; pass explicit files or directories containing .pot/.potfile files and backups.")
    return sorted(files)


def parse_record(line: bytes, separator: bytes = b":", field=None, dialect="auto"):
    return parse_pot_record(line, separator, field, dialect)


def build(files: list[Path], output_root: Path, separator=b":", field=None, strict=False, progress=None, wordlists=None, dialect="auto", on_progress=None) -> tuple[Path, dict]:
    """Stage outputs privately, then publish a complete timestamped run atomically."""
    if not separator or b"\n" in separator or b"\r" in separator or (field is not None and field < 1):
        raise ValueError("Use a nonempty separator without newlines, and password field >= 1")
    output_root = output_root.resolve()
    wordlists = sorted({p.resolve() for p in wordlists or []})
    wordlist_paths = set(wordlists)
    sources = [(p, "potfile") for p in files if p.resolve() not in wordlist_paths]
    sources += [(p, "plaintext") for p in wordlists]
    total_bytes = sum(path.stat().st_size for path, _ in sources) if on_progress else 0
    read_bytes = 0
    last_report = 0
    def report(phase, label, **values):
        if on_progress:
            on_progress({'phase': phase, 'label': label, **values})
    report('read', f'Reading {len(sources)} input files', completed=0, total=total_bytes, records=0)
    output_root.mkdir(parents=True, exist_ok=True)
    final = output_root / datetime.now().strftime("results-%Y%m%d-%H%M%S-%f")
    summary = {"version": VERSION, "parser_revision": PARSER_REVISION, "input_format": dialect,
               "created": datetime.now().astimezone().isoformat(),
               "separator_hex": separator.hex(), "password_field": field,
               "input_lines": 0, "blank_lines": 0, "valid_records": 0, "wordlist_records": 0,
               "rejected_records": 0, "crlf_lines": 0, "sources": []}
    with tempfile.TemporaryDirectory(prefix=".potofgold-", dir=output_root) as staging:
        stage = Path(staging)
        publish = stage / "publish"
        publish.mkdir()
        connection = sqlite3.connect(stage / "dedup.sqlite")
        try:
            # This database is disposable scratch, never a published result.
            # Crash recovery rebuilds from unchanged inputs instead of a journal.
            connection.execute("PRAGMA journal_mode = OFF")
            connection.execute("PRAGMA synchronous = OFF")
            connection.execute("PRAGMA cache_size = -16384")
            connection.execute("PRAGMA temp_store = FILE")
            connection.execute("CREATE TABLE entries (record BLOB PRIMARY KEY, hash BLOB NOT NULL, password BLOB NOT NULL) WITHOUT ROWID")
            connection.execute("CREATE TABLE passwords (password BLOB PRIMARY KEY) WITHOUT ROWID")
            with (publish / "rejected.jsonl").open("w", encoding="utf-8") as rejects:
                for index, (source, source_format) in enumerate(sources, 1):
                    if progress:
                        progress(f"Reading {index}/{len(sources)} ({source_format}): {source.name}")
                    info = {"path": str(source), "format": source_format, "lines": 0, "valid": 0, "rejected": 0}
                    digest = hashlib.sha256()
                    for number, line, raw, hygiene in source_lines(source):
                        digest.update(raw)
                        info["lines"] += 1
                        summary["input_lines"] += 1
                        read_bytes += len(raw)
                        if read_bytes - last_report >= 65536:
                            report('read', f'Reading {index}/{len(sources)}: {source.name}',
                                   completed=read_bytes, total=total_bytes, records=summary['input_lines'])
                            last_report = read_bytes
                        summary["crlf_lines"] += hygiene['crlf_lines']
                        summary['utf8_bom_files'] = summary.get('utf8_bom_files', 0)+hygiene['utf8_bom']
                        summary['bare_cr_bytes'] = summary.get('bare_cr_bytes', 0)+hygiene['bare_cr_bytes']
                        if not line and source_format == "potfile":
                            summary["blank_lines"] += 1
                            continue
                        try:
                            if source_format == "potfile":
                                hash_part, password = parse_record(line, separator, field, dialect)
                            else:
                                password = line  # Plaintext is literal, including $HEX[] and colons.
                        except ValueError as error:
                            if strict:
                                raise ValueError(f"{source.name}:{number}: {error}") from error
                            rejects.write(json.dumps({"source": str(source), "line": number,
                                                      "reason": str(error), "record_hex": line.hex()}) + "\n")
                            info["rejected"] += 1
                            summary["rejected_records"] += 1
                            continue
                        if source_format == "potfile":
                            connection.execute("INSERT OR IGNORE INTO entries VALUES (?, ?, ?)", (line, hash_part, password))
                            summary["valid_records"] += 1
                        else:
                            summary["wordlist_records"] += 1
                        connection.execute("INSERT OR IGNORE INTO passwords VALUES (?)", (password,))
                        info["valid"] += 1
                        if (summary["valid_records"] + summary["wordlist_records"]) % 10000 == 0:
                            connection.commit()
                    report('read', f'Read {index}/{len(sources)} input files', completed=read_bytes,
                           total=total_bytes, records=summary['input_lines'])
                    info["sha256"] = digest.hexdigest()
                    summary["sources"].append(info)
            connection.commit()
            if not summary["valid_records"] and not summary["wordlist_records"]:
                raise ValueError("No valid input records found; no results were published")
            report('analyse', 'Deduplicating and checking conflicting mappings')
            summary["unique_entries"] = connection.execute("SELECT COUNT(*) FROM entries").fetchone()[0]
            summary["unique_passwords"] = connection.execute("SELECT COUNT(*) FROM passwords").fetchone()[0]
            summary["duplicate_records"] = summary["valid_records"] - summary["unique_entries"]
            # Preserve competing mappings instead of silently selecting a password.
            connection.execute("CREATE INDEX by_hash ON entries(hash)")
            summary["conflicting_hashes"] = connection.execute(
                "SELECT COUNT(*) FROM (SELECT hash FROM entries GROUP BY hash HAVING COUNT(DISTINCT password) > 1)"
            ).fetchone()[0]
            report('write', 'Writing merged entries and lossless password exports')
            with (publish / "merged.potfile").open("wb") as merged:
                for record, hash_part, password in connection.execute("SELECT record, hash, password FROM entries ORDER BY record"):
                    # Appending LF to a literal trailing CR would create a CRLF boundary
                    # and lose a password byte on the next read. HEX preserves it.
                    if record.endswith(b"\r"):
                        record = hash_part + separator + b"$HEX[" + password.hex().encode("ascii") + b"]"
                    merged.write(record + b"\n")
            summary["plaintext_passwords"] = 0
            summary["newline_passwords_omitted"] = 0
            with (publish / "passwords.txt").open("wb") as plain, (publish / "passwords.hex.txt").open("w", encoding="ascii", newline="\n") as hexadecimal:
                for (password,) in connection.execute("SELECT password FROM passwords ORDER BY password"):
                    hexadecimal.write(password.hex() + "\n")
                    if b"\n" in password or b"\r" in password:
                        summary["newline_passwords_omitted"] += 1
                    else:
                        plain.write(password + b"\n")
                        summary["plaintext_passwords"] += 1
            (publish / "summary.json").write_text(json.dumps(summary, indent=2) + "\n", encoding="utf-8")
            report('verify', 'Checksumming exports and writing manifest')
            outputs = {}
            for role, name in (('merged', 'merged.potfile'), ('passwords', 'passwords.txt'), ('passwords_hex', 'passwords.hex.txt')):
                value = hashlib.sha256()
                with (publish/name).open('rb') as stream:
                    for chunk in iter(lambda: stream.read(1024*1024), b''):
                        value.update(chunk)
                outputs[role] = {'path': name, 'sha256': value.hexdigest()}
            export = {'schema': 'potofgold.export.v1', 'version': VERSION, 'parser_revision': PARSER_REVISION,
                      'input_format': dialect, 'separator_hex': separator.hex(), 'password_field': field,
                      'counts': {key: summary[key] for key in ('valid_records', 'wordlist_records', 'unique_entries', 'unique_passwords', 'rejected_records', 'conflicting_hashes')},
                      'outputs': outputs}
            (publish/'export.json').write_text(json.dumps(export, indent=2)+'\n', encoding='utf-8')
            log = [f"potofgold {VERSION}", f"Created: {summary['created']}"]
            for key in ("input_lines", "blank_lines", "valid_records", "wordlist_records", "rejected_records", "unique_entries",
                        "duplicate_records", "unique_passwords", "plaintext_passwords", "newline_passwords_omitted", "conflicting_hashes", "crlf_lines"):
                log.append(f"{key}: {summary[key]:,}")
            log.append("Source files were read only. See summary.json for input SHA-256 digests.")
            (publish / "run.log").write_text("\n".join(log) + "\n", encoding="utf-8")
        finally:
            connection.close()
        # A same-volume rename prevents partially written results appearing as a run.
        report('publish', 'Publishing complete result folder')
        publish.rename(final)
    return final, summary


def main(argv=None) -> int:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("inputs", nargs="*", help="Potfiles, directories, or quoted wildcard patterns")
    parser.add_argument("--wordlist", action="append", default=[], help="Plaintext password file or wildcard; repeat to add multiple files, excluding them from potfile parsing")
    parser.add_argument("--version", action="version", version=f"potofgold {VERSION}")
    parser.add_argument("-o", "--output-root", type=Path, default=Path.cwd(), help="Parent of a new results-timestamp folder")
    parser.add_argument("--no-recursive", action="store_true", help="Scan only the top level of input directories")
    parser.add_argument("--separator", default=":", help="Potfile separator (default colon)")
    parser.add_argument("--format", choices=["auto", "hashcat", "john"], default="auto", help="Hashcat uses its canonical final-separator/HEX convention; auto rejects unknown multi-field layouts")
    parser.add_argument("--password-field", type=int, help="Explicit layout override: number of separators before password")
    parser.add_argument('--normalize', action='store_true', help='Write normalized copies only, without merging or extracting')
    parser.add_argument('--input-encoding', default='auto', help='Normalization only: BOM-based auto, bytes, or an explicit text codec')
    parser.add_argument('--line-endings', choices=('lf', 'crlf', 'preserve'), default='lf', help='Normalization output record endings')
    parser.add_argument('--cr-is-newline', action='store_true', help='Normalization only: explicitly interpret standalone CR as a record ending')
    parser.add_argument("--strict", action="store_true", help="Fail on the first malformed record without publishing results")
    parser.add_argument('--no-banner', action='store_true', help='Hide the terminal artwork; progress and results remain visible')
    parser.add_argument('--no-colour', '--no-color', action='store_true', help='Disable ANSI colours; also respects NO_COLOR')
    args = parser.parse_args(argv)
    if not args.inputs and not args.wordlist:
        parser.error("Provide potfile inputs or --wordlist")
    ui = TerminalUI(no_banner=args.no_banner, no_colour=args.no_colour)
    ui.banner(VERSION)
    try:
        files = discover(args.inputs, not args.no_recursive) if args.inputs else []
        wordlists = discover(args.wordlist, not args.no_recursive) if args.wordlist else []
        if args.normalize:
            if __package__:
                from .normalize_inputs import normalize_files
            else:
                from normalize_inputs import normalize_files
            result, audit = normalize_files(files+wordlists, args.output_root, args.input_encoding, args.line_endings, args.cr_is_newline, wordlists, on_progress=ui.update)
            ui.done('Normalization complete; source files unchanged')
            print(f'potofgold {VERSION}: normalized {len(audit["sources"])} files without modifying sources')
            print('Results: ' + safe_text(result))
            return 0
        if args.input_encoding != 'auto' or args.line_endings != 'lf' or args.cr_is_newline:
            raise ValueError('Encoding/line-ending conversion options require --normalize')
        result, summary = build(files, args.output_root, args.separator.encode("utf-8"), args.password_field,
                                args.strict, wordlists=wordlists, dialect=args.format, on_progress=ui.update)
    except KeyboardInterrupt:
        ui.error('Cancelled')
        return 130
    except (OSError, ValueError, LookupError, sqlite3.Error) as error:
        ui.error(error)
        return 1
    ui.done('Cleanup complete; source files unchanged')
    print(f"potofgold {VERSION}: {summary['valid_records']:,} records -> {summary['unique_entries']:,} unique entries, {summary['unique_passwords']:,} unique passwords")
    print(f"Rejected: {summary['rejected_records']:,}; conflicting hashes: {summary['conflicting_hashes']:,}")
    print(f"Additional plaintext records: {summary['wordlist_records']:,}")
    print('Results: ' + safe_text(result))
    return 0


if __name__ == "__main__":
    sys.exit(main())
