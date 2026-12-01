# Changelog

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
