# Changelog

## 1.2

- Install the `potofgold` command in an isolated environment with pipx.
- Clearer project info bar, quick start, and normalization guidance.
- Install alongside perp with separate package modules and a consistent version display.
- Refreshed synthetic terminal demo for v1.2.


## 1.1

- ASCII terminal banner with version, byte-based read progress, processing phases,
  elapsed time, and normalization file progress.
- Optional `--no-banner` / `--no-colour` (`--no-color`), `NO_COLOR` support,
  and automatic plain redirected output.
- Reproducible synthetic terminal demo in GIF and asciicast formats.

## 1.0

- Standalone Python cleanup pipeline with disk-backed deduplication and source preservation.
- Format-aware Hashcat/John parsing, conflicting-mapping tracking, and rejected-record audits.
- Raw and lossless hex password exports, including empty and binary-byte passwords.
- Copy-based BOM/encoding and LF/CRLF normalization with checksummed conversion audits.
- Versioned, checksummed file handoff to perp for independent password reporting.

## Earlier versions

potofgold began as shell-based potfile cleanup utilities, followed by the Python
0.9 consolidation pipeline. Version 1.0 brings the supported workflow into one
portable Python project.
