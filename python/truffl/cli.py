"""truffl command-line entry point."""

from __future__ import annotations

import argparse
import json
import sys

from truffl import scan_path


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="truffl", description=__doc__)
    sub = parser.add_subparsers(dest="command", required=True)

    scan = sub.add_parser("scan", help="scan a file or image for recoverable fragments")
    scan.add_argument("path", help="path to a file, partition, or raw disk image")
    scan.add_argument(
        "--complete-only",
        action="store_true",
        help="only report fragments that are not truncated at either edge",
    )

    args = parser.parse_args(argv)

    if args.command == "scan":
        fragments = scan_path(args.path)
        if args.complete_only:
            fragments = [f for f in fragments if not f.truncated_head and not f.truncated_tail]
        records = [
            {
                "offset": f.offset,
                "length": f.length,
                "record_type": f.record_type,
                "session_id": f.session_id,
                "uuid": f.uuid,
                "parent_uuid": f.parent_uuid,
                "timestamp": f.timestamp,
                "braces_balanced": f.braces_balanced,
                "truncated_head": f.truncated_head,
                "truncated_tail": f.truncated_tail,
            }
            for f in fragments
        ]
        json.dump(records, sys.stdout, indent=2)
        sys.stdout.write("\n")
        return 0

    return 1


if __name__ == "__main__":
    raise SystemExit(main())
