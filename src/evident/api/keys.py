"""API-key helper: ``python -m evident.api.keys``.

``new``     prints a fresh random key (give it to the client once) and the SHA-256 digest
            to put in ``EVIDENT_API_KEY_SHA256`` or the ``EVIDENT_API_KEYS_FILE``.
``digest``  reads a key from standard input and prints its digest.

The server only needs digests, so plaintext keys never have to be stored in its
configuration. To rotate, add the new digest, move clients over, then delete the old
digest; with a key file the change takes effect without a restart.
"""

from __future__ import annotations

import argparse
import secrets
import sys

from evident.api.security import key_digest

KEY_BYTES = 32


def generate_key() -> str:
    return "evk_" + secrets.token_urlsafe(KEY_BYTES)


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="python -m evident.api.keys")
    sub = parser.add_subparsers(dest="command", required=True)
    sub.add_parser("new", help="generate a key and its digest")
    sub.add_parser("digest", help="print the digest of a key read from stdin")
    args = parser.parse_args(argv)
    if args.command == "new":
        key = generate_key()
        print(f"key:    {key}")
        print(f"sha256: {key_digest(key)}")
        return 0
    # Some shells (for example Windows PowerShell) prepend a UTF-8 byte-order mark when
    # piping text; it is never part of a key, and hashing it would give a wrong digest.
    key = sys.stdin.readline().lstrip("﻿").strip()
    if not key:
        print("no key on standard input", file=sys.stderr)
        return 2
    print(key_digest(key))
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
