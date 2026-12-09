# potofgold project guidance

Never rewrite source inputs. Preserve exact password bytes, explicit normalization, competing mappings, and lossless exports. Keep parser/I/O snapshots compatible with perp.

Apply the Brokendata Project Build conventions when relevant. Keep the README
friendly and user-facing; see [development guidance](docs/development.md) for
packaging, tests, and release details. Do not change unrelated companion tools.
Use synthetic fixtures and preserve source data. Do not infer permission to
publish, upload findings, or run live assessments from a documentation change.

Checks: `python -B -m unittest discover -s tests -q`; build and exercise the installed wheel.
