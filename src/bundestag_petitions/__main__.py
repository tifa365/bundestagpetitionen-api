"""CLI interface: python -m bundestag_petitions

All commands output JSON to stdout.
"""

from __future__ import annotations

import argparse
import dataclasses
import json
import sys
import time
from datetime import datetime

from .client import PetitionClient
from ._exceptions import (
    EmptyResultError,
    InvalidResponseError,
    ParseError,
    PetitionNotFoundError,
)

# Exit codes
_OK = 0
_ARGS_ERROR = 2
_NOT_FOUND = 3
_PARSE_ERROR = 4
_NETWORK_ERROR = 5


def _json_default(obj: object) -> object:
    if dataclasses.is_dataclass(obj) and not isinstance(obj, type):
        d = dataclasses.asdict(obj)  # type: ignore[arg-type]
        # Drop raw_html unless explicitly captured
        d.pop("raw_html", None)
        return d
    if isinstance(obj, datetime):
        return obj.isoformat()
    raise TypeError(f"Not serializable: {type(obj)}")


def _output(data: object, args: argparse.Namespace) -> None:
    """Write data to stdout or file, in the requested format."""
    kwargs = {"default": _json_default, "ensure_ascii": False}
    if args.pretty:
        kwargs["indent"] = 2

    if args.jsonl and dataclasses.is_dataclass(data):
        d = dataclasses.asdict(data)  # type: ignore[arg-type]
        items = d.get("items")
        if isinstance(items, list):
            lines = [json.dumps(item, **kwargs) for item in items]
            text = "\n".join(lines) + "\n"
        else:
            text = json.dumps(d, **kwargs) + "\n"
    else:
        text = json.dumps(data, **kwargs) + "\n"

    if args.out:
        with open(args.out, "w", encoding="utf-8") as f:
            f.write(text)
    else:
        sys.stdout.write(text)


def _client(args: argparse.Namespace) -> PetitionClient:
    delay = getattr(args, "delay", 0)
    if delay > 0:
        time.sleep(delay)
    return PetitionClient(
        capture_html=getattr(args, "raw_html", False),
        cookie_jar=getattr(args, "cookie_jar", None),
    )


# ── Commands ──────────────────────────────────────────────────────


def cmd_list(args: argparse.Namespace) -> int:
    with _client(args) as client:
        result = client.list_petitions(
            status=args.status,
            page=args.page,
            batchsize=args.batchsize,
            sort=args.sort,
            view=args.view,
        )
    if args.raw_html and result.raw_html:
        sys.stdout.write(result.raw_html)
        return _OK
    _output(result, args)
    return _OK


def cmd_search(args: argparse.Namespace) -> int:
    with _client(args) as client:
        result = client.search_petitions(
            args.text,
            status=args.status,
            page=args.page,
            batchsize=args.batchsize,
        )
    if args.raw_html and result.raw_html:
        sys.stdout.write(result.raw_html)
        return _OK
    _output(result, args)
    return _OK


def cmd_detail(args: argparse.Namespace) -> int:
    with _client(args) as client:
        detail = client.get_petition(
            year=args.year,
            month=args.month,
            day=args.day,
            petition_id=args.id,
        )
    _output(detail, args)
    return _OK


def cmd_forum(args: argparse.Namespace) -> int:
    with _client(args) as client:
        result = client.get_forum_comments(
            year=args.year,
            month=args.month,
            day=args.day,
            petition_id=args.id,
            page=args.page,
        )
    if args.raw_html and result.raw_html:
        sys.stdout.write(result.raw_html)
        return _OK
    _output(result, args)
    return _OK


def cmd_signatures(args: argparse.Namespace) -> int:
    with _client(args) as client:
        count = client.get_signature_count(
            year=args.year,
            month=args.month,
            day=args.day,
            petition_id=args.id,
        )
    print(count)
    return _OK


# ── Shared arguments ─────────────────────────────────────────────


def _add_petition_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--year", type=int, required=True, help="Creation year")
    parser.add_argument("--month", type=int, required=True, help="Creation month (1-12)")
    parser.add_argument("--day", type=int, required=True, help="Creation day (1-31)")
    parser.add_argument("--id", type=int, required=True, help="Petition ID number")


def _add_output_args(parser: argparse.ArgumentParser) -> None:
    parser.add_argument("--pretty", action="store_true", help="Indent JSON output")
    parser.add_argument("--jsonl", action="store_true", help="One JSON object per line")
    parser.add_argument("--raw-html", action="store_true", help="Dump raw HTML response")
    parser.add_argument("--out", type=str, default=None, help="Write output to file")
    parser.add_argument("--debug", action="store_true", help="Print debug info to stderr")
    parser.add_argument("--cookie-jar", type=str, default=None, help="Path to persist cookies")
    parser.add_argument("--delay", type=float, default=0, help="Seconds to wait before request (politeness)")


# ── Main ──────────────────────────────────────────────────────────


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(
        prog="bundestag-petitions",
        description="CLI client for the Bundestag ePetitions platform",
    )
    subparsers = parser.add_subparsers(dest="command", required=True)

    # list
    p_list = subparsers.add_parser("list", help="List petitions")
    p_list.add_argument("--status", type=int, choices=[2, 3, 4], default=2)
    p_list.add_argument("--page", type=int, default=0)
    p_list.add_argument("--batchsize", type=int, choices=[4, 8, 10, 12], default=10)
    p_list.add_argument("--sort", type=str, default=None)
    p_list.add_argument("--view", choices=["cards", "table"], default="cards")
    _add_output_args(p_list)
    p_list.set_defaults(func=cmd_list)

    # search
    p_search = subparsers.add_parser("search", help="Search petitions by keyword")
    p_search.add_argument("text", help="Search term")
    p_search.add_argument("--status", type=int, choices=[2, 3], default=2)
    p_search.add_argument("--page", type=int, default=0)
    p_search.add_argument("--batchsize", type=int, choices=[4, 8, 10, 12], default=10)
    _add_output_args(p_search)
    p_search.set_defaults(func=cmd_search)

    # detail
    p_detail = subparsers.add_parser("detail", help="Get petition details")
    _add_petition_args(p_detail)
    _add_output_args(p_detail)
    p_detail.set_defaults(func=cmd_detail)

    # forum
    p_forum = subparsers.add_parser("forum", help="Get forum comments")
    _add_petition_args(p_forum)
    p_forum.add_argument("--page", type=int, default=0)
    _add_output_args(p_forum)
    p_forum.set_defaults(func=cmd_forum)

    # signatures
    p_sig = subparsers.add_parser("signatures", help="Get signature count")
    _add_petition_args(p_sig)
    _add_output_args(p_sig)
    p_sig.set_defaults(func=cmd_signatures)

    args = parser.parse_args(argv)

    if getattr(args, "debug", False):
        import logging
        logging.basicConfig(level=logging.DEBUG, stream=sys.stderr)

    try:
        return args.func(args)
    except PetitionNotFoundError as e:
        print(f"Error: {e}", file=sys.stderr)
        return _NOT_FOUND
    except (InvalidResponseError, EmptyResultError) as e:
        print(f"Error: {e}", file=sys.stderr)
        return _NETWORK_ERROR
    except ParseError as e:
        print(f"Parse error: {e}", file=sys.stderr)
        return _PARSE_ERROR
    except KeyboardInterrupt:
        return 130
    except Exception as e:
        print(f"Unexpected error: {e}", file=sys.stderr)
        return _NETWORK_ERROR


if __name__ == "__main__":
    sys.exit(main())
