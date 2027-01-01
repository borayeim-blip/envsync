# EnvSync

**Keep your environment files in sync without exposing secrets.**

A small, dependency-free Python CLI to check local dotenv keys against a shared
template before running, testing or deploying a project. Works with Python
3.10+ on Linux, macOS and Windows.

## Install

```sh
python -m pip install git+https://github.com/borayeim-blip/envsync.git
envsync --version
```

To develop from a local checkout, use `python -m pip install .`.

## Quick start

Run from a project containing `.env` and `.env.example`:

```sh
envsync check
envsync check --format json
envsync check --format markdown
envsync check --env examples/demo.env --example examples/demo.env.example
```

EnvSync lists expected keys missing from your environment, extra local keys,
empty local assignments, duplicates (in either file), and malformed line
numbers (in either file). Blank example values are intentional and do not
cause an error. If any occurrence of a duplicated local key is empty, it is
also listed as empty. Key names are output; **values and raw dotenv lines are
never printed**.

## Generate a blank template

```sh
envsync template --env .env --output .env.example
```

Only valid key names and blank placeholders are written, in input order.
The command refuses to overwrite an existing file, including an existing
symlink. Fix malformed lines and duplicates before generating. Review the
template before committing: variable names themselves may be sensitive.

## Exit codes

| Code | Meaning |
| --- | --- |
| 0 | Check passed or new template created |
| 1 | Issues found (missing, extra, empty, duplicate or malformed assignments) |
| 2 | Invalid arguments, unreadable/invalid UTF-8 input or output cannot be created |

Example CI check: install EnvSync and run `envsync check --env .env --example
.env.example` using an appropriately provisioned environment file. Don't publish
CI artifacts or reports containing confidential variable names.

## Supported syntax & limits

- UTF-8 text with optional BOM and LF or CRLF.
- Blank lines, full-line comments, optional `export` and whitespace around `=`.
- ASCII keys matching `[A-Za-z_][A-Za-z0-9_]*`.
- Single/double-quoted single-line values and inline comments.
- Empty equals, quoted empty values, and comment-only values are empty.

EnvSync never executes, expands or sources values. It does not validate
credential correctness, interpolate variables, parse multiline values, or
implement a shell. Unsupported multiline or assignments with unmatched
quotes and trailing unquoted backslashes are reported as malformed by line number.
For ambiguous values, the remainder of the file is not interpreted as keys,
so the report may be incomplete until the syntax is fixed. Use project-specific dotenv
syntax when needed.

## Development

```sh
python -m pip install .
python -m unittest discover -s tests -v
```

MIT © YEIM BORA.
