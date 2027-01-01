"""EnvSync CLI. Keep values out of all returned structures and diagnostics."""
from __future__ import annotations

import argparse
import json
from dataclasses import dataclass, field
from pathlib import Path
import re
import sys

from . import __version__

ASSIGNMENT = re.compile(r"^(?:export\s+)?([A-Za-z_][A-Za-z0-9_]*)\s*=\s*(.*)$")


@dataclass
class Dotenv:
    keys: dict[str, list[int]] = field(default_factory=dict)
    empty: set[str] = field(default_factory=set)
    malformed: list[int] = field(default_factory=list)

    @property
    def duplicates(self) -> dict[str, list[int]]:
        return {key: lines for key, lines in sorted(self.keys.items()) if len(lines) > 1}


def classify(value: str) -> bool | None:
    """True for empty, False for nonempty, None for unsupported/malformed."""
    value = value.strip()
    if not value or value.startswith("#"):
        return True
    if value[0] in ("'", '"'):
        quote = value[0]
        escaped = False
        for pos in range(1, len(value)):
            char = value[pos]
            if escaped:
                escaped = False
            elif char == "\\" and quote == '"':
                escaped = True
            elif char == quote:
                suffix = value[pos+1:].strip()
                if suffix and not suffix.startswith("#"):
                    return None
                return pos == 1
        return None
    # A hash within an unquoted token is literal; whitespace starts comments.
    return not re.split(r"\s+#", value, maxsplit=1)[0].strip()


def parse(path: Path) -> Dotenv:
    result = Dotenv()
    incomplete = False
    with path.open(encoding="utf-8-sig") as stream:
        for number, raw in enumerate(stream, 1):
            if incomplete:
                result.malformed.append(number)
                continue
            line = raw.strip()
            if not line or line.startswith("#"):
                continue
            match = ASSIGNMENT.fullmatch(line)
            if not match:
                result.malformed.append(number)
                continue
            key, value = match.groups()
            empty = classify(value)
            if empty is None or (value.rstrip().endswith(chr(92)) and not value.lstrip().startswith(("'", '"'))):
                # Fail closed: later physical lines could belong to a secret
                # multiline value. Do not interpret them as separate keys.
                result.malformed.append(number)
                incomplete = True
                continue
            result.keys.setdefault(key, []).append(number)
            if empty:
                result.empty.add(key)
    return result


def compare(env: Dotenv, example: Dotenv) -> dict:
    return {
        "missing": sorted(example.keys.keys() - env.keys.keys()),
        "extra": sorted(env.keys.keys() - example.keys.keys()),
        "empty": sorted(env.empty),
        "duplicates": {"env": env.duplicates, "example": example.duplicates},
        "malformed": {"env": env.malformed, "example": example.malformed},
    }


def has_issues(report: dict) -> bool:
    return bool(report["missing"] or report["extra"] or report["empty"]
                or any(report["duplicates"].values())
                or any(report["malformed"].values()))


def render(report: dict, mode: str) -> None:
    if mode == "json":
        print(json.dumps(report, indent=2))
        return
    markdown = mode == "markdown"
    if markdown:
        print("# EnvSync report\n")
    for label in ("missing", "extra", "empty"):
        entries = report[label]
        print(f"{'## ' if markdown else ''}{label.title()} ({len(entries)})")
        for key in entries:
            print(f"- {key}")
        if not entries:
            print("None")
        if markdown:
            print()
    for group in ("duplicates", "malformed"):
        for kind in ("env", "example"):
            entries = report[group][kind]
            print(f"{'## ' if markdown else ''}{group.title()} ({kind}, {len(entries)})")
            if isinstance(entries, dict):
                for key, lines in entries.items():
                    print(f"- {key}: lines {', '.join(map(str, lines))}")
            else:
                for line in entries:
                    print(f"- Line {line}")
            if not entries:
                print("None")
            if markdown:
                print()


def make_template(env: Dotenv, target: Path) -> None:
    # Exclusive creation protects existing files and symlinks.
    with target.open("x", encoding="utf-8", newline="\n") as stream:
        stream.write("# EnvSync template. Add values locally; never commit secrets.\n")
        for key in env.keys:
            stream.write(f"{key}=\n")


class SafeParser(argparse.ArgumentParser):
    def error(self, message: str) -> None:
        # argparse otherwise echoes arbitrary command-line arguments.
        self.exit(2, "EnvSync: invalid arguments. See --help.\n")


def main(argv: list[str] | None = None) -> int:
    parser = SafeParser(prog="envsync", description="Compare dotenv keys without exposing values.")
    parser.add_argument("--version", action="version", version=f"%(prog)s {__version__}")
    sub = parser.add_subparsers(dest="command", required=True, parser_class=SafeParser)
    check = sub.add_parser("check", help="Compare local and example files")
    check.add_argument("--env", type=Path, default=Path(".env"))
    check.add_argument("--example", type=Path, default=Path(".env.example"))
    check.add_argument("--format", choices=("text", "json", "markdown"), default="text")
    template = sub.add_parser("template", help="Create a new example with blank values")
    template.add_argument("--env", type=Path, default=Path(".env"))
    template.add_argument("--output", type=Path, default=Path(".env.example"))
    args = parser.parse_args(argv)
    try:
        env = parse(args.env)
    except (OSError, UnicodeError):
        print("EnvSync: cannot read the environment file as UTF-8.", file=sys.stderr)
        return 2
    if args.command == "check":
        try:
            example = parse(args.example)
        except (OSError, UnicodeError):
            print("EnvSync: cannot read the example file as UTF-8.", file=sys.stderr)
            return 2
        report = compare(env, example)
        render(report, args.format)
        return int(has_issues(report))
    if env.malformed or env.duplicates:
        print("EnvSync: fix malformed or duplicate assignments before generating a template.", file=sys.stderr)
        return 1
    try:
        make_template(env, args.output)
    except FileExistsError:
        print("EnvSync: output already exists; nothing was overwritten.", file=sys.stderr)
        return 2
    except OSError:
        print("EnvSync: could not create a new template.", file=sys.stderr)
        return 2
    print(f"Created a template containing {len(env.keys)} blank keys.")
    return 0
