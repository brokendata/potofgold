# Developing potofgold

Install development extras in a virtual environment with
`python -m pip install -e '.[dev]'`. Run
`python -B -m unittest discover -s tests -q`.

`_version.py` supplies the runtime and package version. The installed package
uses relative imports so it can coexist with perp without shared top-level
module collisions. The tools still exchange files through `export.json`; they
do not depend on one another's installation.

`potfile_parser.py` and `potfile_io.py` are maintained snapshots shared with perp.
Keep their contents and parser revision consistent and run both suites when
changing them. The optional companion test can use `PERP_SCRIPT`.

`python scripts/build_terminal_demo.py` rebuilds synthetic terminal media.
Pillow is only needed by that development script. Private `testdata/`, historical
shell scripts, and local results are excluded from packages.

Build with `python -m build`. Install the wheel in a clean environment and run
version/help, normalization, and consolidation from outside the checkout.
`MANIFEST.in` and `scripts/prepare_release.py` explicitly list reviewed source
files and synthetic fixtures. Keep both lists current. Write development builds
to a new artifact folder rather than replacing published release downloads.
