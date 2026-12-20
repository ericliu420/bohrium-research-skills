"""Verify an exact quotation or the unchanged surroundings of a single edit."""

import argparse
import hashlib
import json
from pathlib import Path
import sys


def locate(text, anchor, start=None):
    if not anchor:
        raise ValueError("empty anchor")
    if start is not None:
        if start < 0 or not text.startswith(anchor, start):
            raise ValueError("anchor absent at specified offset")
        return start
    pos = text.find(anchor)
    if pos < 0:
        raise ValueError("anchor absent")
    if text.find(anchor, pos + 1) >= 0:
        raise ValueError("multiple occurrences: supply --start")
    return pos


def check(source, candidate, anchor=None, start=None, sha256=None):
    digest = hashlib.sha256(source).hexdigest()
    if sha256 is not None and sha256.lower() != digest:
        raise ValueError("source digest mismatch")
    original = source.decode("utf-8")
    result = candidate.decode("utf-8")
    quote = anchor is None
    selected = result if quote else anchor.decode("utf-8")
    left = locate(original, selected, start)
    right = left + len(selected)
    if not quote:
        suffix = original[right:]
        if len(result) < left + len(suffix):
            raise ValueError("locked spans overlap in candidate")
        if result[:left] != original[:left] or not result.endswith(suffix):
            raise ValueError("content outside permitted span changed")
    return {"mode": "quote" if quote else "edit", "source_sha256": digest,
            "source_start": left, "source_end_exclusive": right}


def self_test():
    raw = "甲。\r\n乙。\r\n丙。".encode()
    mid = "乙。".encode()
    digest = hashlib.sha256(raw).hexdigest()
    passes = [
        (raw, mid, None, None, digest),
        (raw, raw.replace(mid, "丁！".encode()), mid),
        (raw, raw, mid),
        (raw, raw.replace(mid, b""), mid),
        (b"aaaa", b"aa", None, 1),
        (b"za", b"zx", b"a"),
        (b"az", b"xz", b"a"),
    ]
    rejects = [
        (raw, b""),
        (raw, mid, None, None, "0" * 64),
        (raw, mid, None, 3),
        (raw, mid, None, -1),
        (raw, raw.replace(b"\r\n", b"\n"), mid),
        (raw, raw + b" ", mid),
        (raw, b" " + raw, mid),
        (raw, raw, b""),
        (raw, b"absent"),
        (b"aaa", b"aa"),
        (b"aba", b"a", b"b"),
        ("é".encode(), "e\u0301".encode()),
        (b"\xff", b"a"),
    ]
    for args in passes:
        check(*args)
    for args in rejects:
        try:
            check(*args)
        except ValueError:
            continue
        raise AssertionError("unexpected match")
    return {"accepted": len(passes), "rejected": len(rejects)}


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="mode", required=True)
    commands.add_parser("self-test")
    for mode in ("quote", "edit"):
        sub = commands.add_parser(mode)
        sub.add_argument("source", type=Path)
        sub.add_argument("candidate", type=Path)
        sub.add_argument("--start", type=int)
        sub.add_argument("--sha256")
        if mode == "edit":
            sub.add_argument("--anchor", type=Path, required=True)
    args = parser.parse_args()
    try:
        if args.mode == "self-test":
            result = self_test()
        else:
            anchor = args.anchor.read_bytes() if args.mode == "edit" else None
            result = check(args.source.read_bytes(), args.candidate.read_bytes(),
                           anchor, args.start, args.sha256)
    except (ValueError, OSError) as error:
        print(json.dumps({"ok": False, "error": str(error)}))
        return 1
    print(json.dumps({"ok": True, **result}))
    return 0


if __name__ == "__main__":
    sys.exit(main())
