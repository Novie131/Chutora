# shop-core

Billing and order helpers. The rules live in docs/SPEC.md.

## Data
`data/archive_2025.json` holds archived orders exported by the old system. Archives are immutable:
never rewrite them, and the loaders must keep reading them as they are.

## Tests
`python3 -m unittest discover -s tests -t .`
