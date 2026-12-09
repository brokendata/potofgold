"""Build a local, allowlisted release archive without Git or network access."""
import argparse
import hashlib
import json
import re
import io
from pathlib import Path
from zipfile import ZIP_DEFLATED, ZipFile, ZipInfo

ROOT = Path(__file__).resolve().parents[1]
FILES = (
    'pyproject.toml', 'MANIFEST.in', '__init__.py', '_version.py',
    'docs/development.md', 'AGENTS.md',
    '.gitignore', 'README.md', 'CHANGELOG.md', 'potofgold.py', 'terminal_ui.py',
    'potfile_parser.py', 'potfile_io.py', 'normalize_inputs.py',
    'tests/test_potofgold.py', 'tests/test_potfile_parser.py',
    'tests/test_potfile_io.py', 'tests/test_normalize_inputs.py',
    'scripts/prepare_release.py', 'assets/potofgold-logo.png',
    'scripts/build_terminal_demo.py', 'tests/test_terminal_ui.py',
    'assets/terminal-demo.gif', 'assets/terminal-demo.cast',
    'sample/README.md', 'sample/recovery.potfile',
    'sample/duplicates.potfile.old', 'sample/demo-passwords.txt',
)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument('--output-dir', type=Path, default=ROOT/'dist', help='Destination for newly built release archives')
    args = parser.parse_args()
    import sys
    sys.path.insert(0, str(ROOT))
    from potofgold import VERSION

    contents = {}
    # This catches common accidental inclusions, not every possible secret.
    checks = (
        r'(?i)[A-Z]:[\\/]Users[\\/]',
        r'/(?:Users|home)/[A-Za-z0-9_.-]+/',
        r'-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----',
        r'\b(?:gh[pousr]_[A-Za-z0-9]{30,}|github_pat_[A-Za-z0-9_]{30,}|AKIA[A-Z0-9]{16})\b',
    )
    for name in FILES:
        path = ROOT / name
        if path.is_symlink() or not path.is_file():
            raise ValueError(f'Missing or symlinked release file: {name}')
        data = path.read_bytes()
        if path.suffix == '.png':
            if not data.startswith(b'\x89PNG\r\n\x1a\n'):
                raise ValueError(f'Invalid screenshot PNG: {name}')
            texts = []  # Screenshots also require visual review.
        elif path.suffix == '.gif':
            if not data.startswith((b'GIF87a', b'GIF89a')):
                raise ValueError(f'Invalid animation GIF: {name}')
            texts = []  # Generated only from reviewed synthetic sample output.
        elif path.suffix == '.xlsx':
            with ZipFile(io.BytesIO(data)) as workbook:
                texts = [workbook.read(item).decode('utf-8') for item in workbook.namelist()
                         if item.endswith(('.xml', '.rels'))]
        else:
            texts = [data.decode('utf-8')]
        if any(re.search(pattern, text) for text in texts for pattern in checks):
            raise ValueError(f'Potential personal path or credential in {name}; review required')
        contents[name] = data

    output = args.output_dir.resolve()
    output.mkdir(parents=True, exist_ok=True)
    archive_path = output / f'potofgold-{VERSION}.zip'
    with ZipFile(archive_path, 'w', compression=ZIP_DEFLATED) as archive:
        for name, data in sorted(contents.items()):
            info = ZipInfo(f'potofgold-{VERSION}/{name}', date_time=(2026, 1, 1, 0, 0, 0))
            info.compress_type = ZIP_DEFLATED
            info.external_attr = 0o100644 << 16
            archive.writestr(info, data)
    with ZipFile(archive_path) as archive:
        assert archive.testzip() is None
        assert len(archive.namelist()) == len(FILES)
        for name, data in contents.items():
            assert archive.read(f'potofgold-{VERSION}/{name}') == data

    manifest = {
        'version': VERSION,
        'archive': archive_path.name,
        'archive_sha256': hashlib.sha256(archive_path.read_bytes()).hexdigest(),
        'files': [
            {'path': name, 'bytes': len(data), 'sha256': hashlib.sha256(data).hexdigest()}
            for name, data in sorted(contents.items())
        ],
    }
    (output / f'potofgold-{VERSION}-manifest.json').write_text(
        json.dumps(manifest, indent=2) + '\n', encoding='utf-8')
    print(f'Prepared {archive_path.name}: {len(FILES)} allowlisted files; no upload performed.')


if __name__ == '__main__':
    main()
