"""``python -m edge_caching`` - the GUI table of saved locations.

The confirm gate lives in the GUI (see ``AGENTS.md``), so there is no
headless apply mode: the flag below only preloads a cache list into the
table, it never writes.
"""

from __future__ import annotations

import argparse

from .gui import main


def cli(argv=None):
    parser = argparse.ArgumentParser(
        prog="edge-caching",
        description="Reconcile Groundspeak .loc cache lists against the saved "
                    "locations on a Garmin Edge, over MTP. Reads and edits a "
                    "table only until the GUI confirms.")
    parser.add_argument(
        "--cache-list", metavar="LOC",
        help="cache list (.loc) to load at start-up")
    args = parser.parse_args(argv)
    return main(cache_list=args.cache_list)


if __name__ == "__main__":
    raise SystemExit(cli())
