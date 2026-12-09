"""Explicit, streaming copy-based normalization. Never rewrites source files."""
import codecs
from datetime import datetime
import hashlib
import json
from pathlib import Path
import tempfile

if __package__:
    from .potfile_io import BOMS, UTF8_BOM
else:
    from potfile_io import BOMS, UTF8_BOM


def digest(path):
    value = hashlib.sha256()
    with Path(path).open('rb') as stream:
        for chunk in iter(lambda: stream.read(1024*1024), b''):
            value.update(chunk)
    return value.hexdigest()


def normalize_one(source, target, encoding='auto', endings='lf', cr_is_newline=False):
    with source.open('rb') as stream:
        prefix = stream.read(4)
    bom = next((name for marker, name in BOMS if prefix.startswith(marker)), 'UTF-8' if prefix.startswith(UTF8_BOM) else None)
    if encoding == 'auto':
        codec = 'utf-32' if bom and bom.startswith('UTF-32') else 'utf-16' if bom and bom.startswith('UTF-16') else 'utf-8-sig' if bom == 'UTF-8' else None
    elif encoding == 'bytes':
        codec = None
        if bom and bom != 'UTF-8':
            raise ValueError(f'{source.name}: {bom} BOM requires explicit text conversion or --input-encoding auto')
    else:
        codec = codecs.lookup(encoding).name
        if bom:
            allowed = {'UTF-8': ('utf-8', 'utf-8-sig'), 'UTF-16LE': ('utf-16', 'utf-16-le'),
                       'UTF-16BE': ('utf-16', 'utf-16-be'), 'UTF-32LE': ('utf-32', 'utf-32-le'),
                       'UTF-32BE': ('utf-32', 'utf-32-be')}
            if codec not in allowed[bom]:
                raise ValueError(f'{source.name}: declared encoding conflicts with {bom} BOM')
    source_stream = source.open('r', encoding=codec, newline='') if codec else source.open('rb')
    empty, cr, lf = ('', '\r', '\n') if codec else (b'', b'\r', b'\n')
    carry, first = empty, True
    info = {'input_encoding': codec or 'bytes', 'detected_bom': bom,
            'output_encoding': 'utf-8' if codec else 'bytes', 'output_bom': False,
            'crlf_sequences': 0, 'lf_endings': 0, 'bare_cr_bytes_or_characters': 0}
    with source_stream as stream, target.open('wb') as output:
        while True:
            part = stream.read(65536)
            if not part and not carry:
                break
            chunk = carry+part
            carry = empty
            if part and chunk.endswith(cr):
                chunk, carry = chunk[:-1], cr
            if first:
                if codec and codec not in ('utf-8-sig', 'utf-16', 'utf-32') and bom and chunk.startswith('\ufeff'):
                    chunk = chunk[1:]
                elif not codec and chunk.startswith(UTF8_BOM):
                    chunk = chunk[len(UTF8_BOM):]
                first = False
            pairs = chunk.count(cr+lf)
            info['crlf_sequences'] += pairs
            info['lf_endings'] += chunk.count(lf)-pairs
            info['bare_cr_bytes_or_characters'] += chunk.count(cr)-pairs
            if endings != 'preserve':
                chunk = chunk.replace(cr+lf, lf)
                if cr_is_newline:
                    chunk = chunk.replace(cr, lf)
                if endings == 'crlf':
                    chunk = chunk.replace(lf, cr+lf)
            output.write(chunk.encode('utf-8') if codec else chunk)
    return info


def normalize_files(files, output_root, encoding='auto', endings='lf', cr_is_newline=False, wordlists=(), on_progress=None):
    if endings not in ('lf', 'crlf', 'preserve') or (endings == 'preserve' and cr_is_newline):
        raise ValueError('Choose lf/crlf/preserve; --cr-is-newline requires lf or crlf')
    if encoding not in ('auto', 'bytes'):
        codecs.lookup(encoding)
    files = list(dict.fromkeys(Path(path).resolve() for path in files))
    if not files:
        raise ValueError('No files to normalize')
    wordlists = {Path(path).resolve() for path in wordlists}
    output_root = Path(output_root).resolve()
    output_root.mkdir(parents=True, exist_ok=True)
    final = output_root/datetime.now().strftime('results-%Y%m%d-%H%M%S-%f')
    audit = {'schema': 'potofgold.normalization.v1', 'created': datetime.now().astimezone().isoformat(),
             'line_endings': endings, 'cr_is_newline': cr_is_newline, 'sources': []}
    if on_progress:
        on_progress({'phase': 'normalize', 'label': f'Normalizing {len(files)} files', 'completed': 0, 'total': len(files)})
    with tempfile.TemporaryDirectory(prefix='.potofgold-', dir=output_root) as temporary:
        publish = Path(temporary)/'publish'
        (publish/'normalized').mkdir(parents=True)
        for index, source in enumerate(files, 1):
            target = publish/'normalized'/f'{index:03d}-{source.name}'
            info = normalize_one(source, target, encoding, endings, cr_is_newline)
            audit['sources'].append({'path': str(source), 'source_role': 'wordlist' if source in wordlists else 'potfile',
                'input_sha256': digest(source), 'output_path': target.relative_to(publish).as_posix(),
                'output_sha256': digest(target), **info})
            if on_progress:
                on_progress({'phase': 'normalize', 'label': f'Normalized {index}/{len(files)} files', 'completed': index, 'total': len(files)})
        if on_progress:
            on_progress({'phase': 'publish', 'label': 'Writing conversion audit and publishing copies'})
        (publish/'normalization.json').write_text(json.dumps(audit, indent=2)+'\n', encoding='utf-8')
        publish.rename(final)
    return final, audit
