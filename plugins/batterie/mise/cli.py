#!/usr/bin/env python3
"""
CLI interface for mise-en-space.

Usage:
    mise search "query"
    mise fetch <file_id_or_url>
    mise get <any googleapis.com URL>
    mise create "Title" --content "markdown"
    mise --home ...    (Sameer's home account instead of the ITV one)

This provides the same functionality as the MCP tools but via command line,
making it accessible to agents that don't support MCP (like pi).

mise's own modules are imported inside the commands, not up here: they fix the
account as they load, so --home has to be read first.
"""

import argparse
import json
import os
import sys
from pathlib import Path
from typing import Any

_FAMILY = Path.home() / ".claude/plugins"
HOME_ACCOUNT = {
    "MISE_EN_SPACE_DATA_DIR": _FAMILY / "data/family-family",
    "MISE_EN_SPACE_OAUTH_CLIENT": _FAMILY
    / "marketplaces/family/plugins/family/mise/planetmodha-client.json",
}


def _use_home_account() -> None:
    """Point this process at the home sign-in, or stop: never fall back to ITV."""
    for name in ("MISE_TOKEN_PATH", "MISE_CREDENTIALS"):
        if os.environ.get(name):
            sys.exit(f"mise: --home and {name} choose different accounts. Unset {name}.")
    for name, path in HOME_ACCOUNT.items():
        if not path.exists():
            sys.exit(f"mise: --home needs {path}, which isn't there.")
        os.environ[name] = str(path)


def _show(result: Any) -> None:
    """Print a result as JSON; exit 1 if it is an error, so a shell can tell."""
    data = result if isinstance(result, dict) else result.to_dict()
    print(json.dumps(data, indent=2))
    if data.get("error"):
        sys.exit(1)


def cmd_search(args: argparse.Namespace) -> None:
    """Search Drive and Gmail."""
    from tools import do_search

    sources = args.sources if args.sources else None
    _show(do_search(args.query, sources, args.max_results, base_path=Path.cwd()))


def cmd_fetch(args: argparse.Namespace) -> None:
    """Fetch content to filesystem."""
    from tools import do_fetch

    _show(do_fetch(args.file_id, base_path=Path.cwd()))


def cmd_get(args: argparse.Namespace) -> None:
    """Print what Google returns for one URL, signed in. Reads only."""
    from tools.raw_get import RawGetError, raw_get

    try:
        email, body = raw_get(args.url)
    except RawGetError as e:
        sys.exit(f"mise: {e}")
    print(f"signed in as {email or 'unknown'}", file=sys.stderr)
    sys.stdout.buffer.write(body)


def cmd_create(args: argparse.Namespace) -> None:
    """Create Google Doc from markdown."""
    from tools import do_create

    content = args.content
    if content is None:
        # Read from stdin if no --content provided
        content = sys.stdin.read()

    _show(do_create(content, args.title, args.type, args.folder))


def main() -> None:
    parser = argparse.ArgumentParser(
        description="Google Workspace content fetching CLI",
        formatter_class=argparse.RawDescriptionHelpFormatter,
        epilog="""
Examples:
    mise search "quarterly reports"
    mise search "from:alice budget" --sources gmail
    mise fetch 1abc123def456
    mise fetch "https://docs.google.com/document/d/1abc.../edit"
    mise --home get "https://gmail.googleapis.com/gmail/v1/users/me/profile"
    mise create "Meeting Notes" --content "# Meeting Notes\\n\\n- Item 1"
    echo "# Notes" | mise create "Notes"
""",
    )
    # Accepted before or after the command. SUPPRESS stops the second default
    # quietly undoing the first.
    home = argparse.ArgumentParser(add_help=False)
    home.add_argument(
        "--home",
        action="store_true",
        default=argparse.SUPPRESS,
        help="Use the planetmodha.com account (default: ITV)",
    )
    parser.add_argument("--home", action="store_true", help="Use the planetmodha.com account (default: ITV)")
    subparsers = parser.add_subparsers(dest="command", required=True)

    # search
    search_p = subparsers.add_parser("search", parents=[home], help="Search Drive and Gmail")
    search_p.add_argument("query", help="Search query")
    search_p.add_argument(
        "--sources",
        nargs="+",
        choices=["drive", "gmail"],
        help="Sources to search (default: both)",
    )
    search_p.add_argument(
        "--max-results",
        type=int,
        default=20,
        help="Maximum results per source (default: 20)",
    )
    search_p.set_defaults(func=cmd_search)

    # fetch
    fetch_p = subparsers.add_parser("fetch", parents=[home], help="Fetch content to .mise/ in the current folder")
    fetch_p.add_argument(
        "file_id",
        help="Drive file ID, Gmail thread ID, or Google URL (Drive, Gmail)",
    )
    fetch_p.set_defaults(func=cmd_fetch)

    # get
    get_p = subparsers.add_parser(
        "get", parents=[home], help="Print the raw reply from any googleapis.com URL"
    )
    get_p.add_argument("url", help="A https://….googleapis.com URL, with its query")
    get_p.set_defaults(func=cmd_get)

    # create
    create_p = subparsers.add_parser("create", parents=[home], help="Create Google Doc from markdown")
    create_p.add_argument("title", help="Document title")
    create_p.add_argument(
        "--content",
        help="Markdown content (or read from stdin)",
    )
    create_p.add_argument(
        "--type",
        choices=["doc", "sheet"],
        default="doc",
        help="Document type (default: doc)",
    )
    create_p.add_argument(
        "--folder",
        help="Destination folder ID",
    )
    create_p.set_defaults(func=cmd_create)

    args = parser.parse_args()
    # Threads already read are kept for 30 days, so Gmail's per-minute limit bites less.
    os.environ.setdefault("MISE_GMAIL_SAVED", "on")
    if args.home:
        _use_home_account()
    args.func(args)


if __name__ == "__main__":
    main()
