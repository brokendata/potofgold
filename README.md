![pot of gold — terminal pot with gold and hex bytes](assets/potofgold-logo.png)

# potofgold

**Clean potfiles. Keep the bytes. Find the gold.**

An independent Python tool for consolidating Hashcat/John potfiles and extracting
deduplicated passwords. Optional copy-based normalization handles BOMs, encodings,
and record endings before parsing. Sources are never modified.

## Release 1.0

- 🧹 Disk-backed deduplication, competing-mapping detection, and rejected-record audits.
- 🧬 Lossless hex password export, including control bytes and empty passwords.
- 📄 Explicit encoding and LF/CRLF normalization into separate copies.
- 🔗 Checksum-verified file handoff to [perp](https://github.com/brokendata/perp) 1.2+.

## Quick start

Requires Python 3.10+; no third-party packages, PowerShell, or external conversion
utilities. Run from this project directory. On Windows, use `python` for `python3`.

```bash
python3 ./potofgold.py ./inputs --format hashcat --output-root ./cleaned
python3 ../perp/perp.py --potofgold-run ./cleaned/results-TIMESTAMP
```

Directories are scanned recursively for `.pot`, `.potfile`, and their backup-name
variants. Explicit paths and quoted wildcards accept other extensions. Previous
result directories are skipped. Use `--wordlist` for plaintext input.

Only select `hashcat` for genuine Hashcat potfiles. The default parser handles
recognized structured layouts and rejects ambiguous field boundaries. Custom
layouts require explicit separator/password-field settings.

## 🧪 Try the synthetic sample

The [sample](sample/README.md) reuses perp's invented account-demo recoveries,
with a BOM/CRLF duplicate file to demonstrate consolidation. No assessment data
is included. The private local `testdata/` directory is excluded from releases.

```bash
python3 ./potofgold.py ./sample --format hashcat --output-root ./cleaned
```

Expect **7 input records → 5 distinct entries and 5 distinct passwords**.

## Options

| Option | Purpose | Default |
| --- | --- | --- |
| `INPUT ...` | Potfiles, directories, or quoted wildcard patterns. | None |
| `--wordlist PATH` | Plaintext password file/pattern; repeatable. | None |
| `-o`, `--output-root PATH` | Parent of a new `results-TIMESTAMP` directory. | Current directory |
| `--no-recursive` | Scan only the top level of directories. | Off |
| `--format auto\|hashcat\|john` | Potfile dialect. | `auto` |
| `--separator TEXT` | Field delimiter. | `:` |
| `--password-field N` | Password starts after the Nth separator. | Format-aware |
| `--strict` | Stop on the first malformed record; publish no partial run. | Quarantine rejects |
| `--normalize` | Write normalized copies only; no merging/extraction. | Off |
| `--input-encoding NAME` | Normalization: BOM-based `auto`, `bytes`, or explicit codec. | `auto` |
| `--line-endings lf\|crlf\|preserve` | Normalization record endings. | `lf` |
| `--cr-is-newline` | Normalization: interpret bare CR as a record break. | Preserve bare CR |
| `--version`, `-h` / `--help` | Version or command help. | — |

## Outputs

| File | Contents |
| --- | --- |
| `merged.potfile` | Distinct original entries; competing passwords for a hash are retained. |
| `passwords.txt` | Distinct raw passwords, one per LF-terminated record; omits passwords containing CR/LF. |
| `passwords.hex.txt` | Complete lossless export: one hex-encoded password per line; blank means empty. |
| `rejected.jsonl` | Rejected records with source/line, reason, and exact record hex. |
| `summary.json`, `run.log` | Counts, conflicts, and input provenance/checksums. |
| `export.json` | Versioned parsing settings and output checksums for perp. |

Outputs contain credentials and may include local source paths. Store them as
assessment evidence. Review rejects and conflicts; successful completion can
include quarantined records unless `--strict` was used.

## 🧬 Normalize a copy

```bash
python3 ./potofgold.py ./old.potfile --normalize --output-root ./normalized
python3 ./potofgold.py ./normalized/results-TIMESTAMP/normalized --format hashcat --output-root ./cleaned

# Known BOM-less legacy text encoding
python3 ./potofgold.py ./legacy.pot --normalize --input-encoding cp1252
```

Normalization creates `normalized/` copies and `normalization.json` with input/
output checksums, chosen codecs, and record-ending counts. It is a separate step.

Auto recognizes UTF-8/16/32 BOMs; other files retain their original bytes. Text
conversion outputs UTF-8 without a BOM. BOM-less encodings require an explicit
codec. Transcoding deliberately changes literal non-ASCII password bytes; use
byte-preserving mode for raw potfiles when their encoding is unknown. ASCII
`$HEX[...]` remains unchanged. Ordinary parsing rejects UTF-16/32 BOMs early.

LF and CRLF delimit records; bare CR stays data unless `--cr-is-newline` is given.
That option cannot be combined with `--line-endings preserve`. Only the initial
BOM is removed. Arbitrary password bytes are supported; binary databases such as
`NTDS.dit`, archives, and executables need appropriate separate extraction.

## 🔗 Reporting with [perp](https://github.com/brokendata/perp)

```bash
# Distinct hash/password entries; retains hash-type context
python3 ../perp/perp.py --potofgold-run ./cleaned/results-TIMESTAMP

# Each distinct password once, using the lossless hex export
python3 ../perp/perp.py --potofgold-run ./cleaned/results-TIMESTAMP --potofgold-view passwords
```

perp validates the selected output checksum and uses manifest parsing settings.
The projects exchange files, without importing or launching each other.
Deduplication removes original occurrence frequencies. Password-only mode has no
hash-type context. Supply a full account inventory to perp for account-based rates.

## Development

```bash
python3 -B -m unittest discover -s tests -q
python3 scripts/prepare_release.py
```

`potfile_parser.py` and `potfile_io.py` are shared snapshots with perp. Keep them
identical and run both test suites after shared changes. The optional integration
test uses a sibling perp checkout or a `PERP_SCRIPT` environment variable.
The release builder allowlists source, tests, and documentation; local inputs,
results, and legacy shell scripts are excluded.
