"""Small byte-oriented input contract shared by perp and potofgold.

No text heuristics: UTF-16/32 BOMs need explicit normalization. All other
password bytes, including NULs and a literal trailing CR at EOF, stay intact.
"""
import fnmatch
from pathlib import Path

BOMS = ((b'\xff\xfe\0\0', 'UTF-32LE'), (b'\0\0\xfe\xff', 'UTF-32BE'),
        (b'\xff\xfe', 'UTF-16LE'), (b'\xfe\xff', 'UTF-16BE'))
UTF8_BOM = b'\xef\xbb\xbf'


def is_potfile(path):
    return any(fnmatch.fnmatchcase(Path(path).name.lower(), pattern)
               for pattern in ('*.pot', '*.pot.*', '*.potfile', '*.potfile.*'))


def validate_byte_input(path):
    with Path(path).open('rb') as stream:
        prefix = stream.read(4)
    for bom, label in BOMS:
        if prefix.startswith(bom):
            raise ValueError(f'{Path(path).name}: {label} BOM detected; normalize a copy with potofgold --normalize first, or explicitly transcode to UTF-8')


def source_lines(path):
    validate_byte_input(path)
    with Path(path).open('rb') as stream:
        for number, raw in enumerate(stream, 1):
            crlf = raw.endswith(b'\r\n')
            bom = number == 1 and raw.startswith(UTF8_BOM)
            line = raw[:-1].removesuffix(b'\r') if raw.endswith(b'\n') else raw
            if bom:
                line = line[len(UTF8_BOM):]
            yield number, line, raw, {'utf8_bom': int(bom), 'crlf_lines': int(crlf),
                                     'lf_lines': int(raw.endswith(b'\n') and not crlf),
                                     'bare_cr_bytes': raw.count(b'\r')-raw.count(b'\r\n')}
