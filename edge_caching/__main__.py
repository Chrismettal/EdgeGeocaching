"""``python -m edge_caching`` - the GUI table of saved locations.

The confirm gate lives in the GUI (see ``AGENTS.md``), so there is no
headless apply mode: the flag below only preloads cache lists - ``.loc``
lists, ``.gpx`` pocket queries and ``.gpx`` cache downloads, any number -
into the table, it never writes.
"""

from __future__ import annotations

import argparse

from .gui import main


def cli(argv=None):
    parser = argparse.ArgumentParser(
        prog="edge-caching",
        description="Helper to put geocaching cache lists (.loc or .gpx) "
                    "on a Garmin Edge")
    parser.add_argument(
        "--cache-list", metavar="LIST", nargs="+",
        help="cache list to load at start-up: a .loc list or a .gpx "
             "pocket query or cache download, any number")
    args = parser.parse_args(argv)
    return main(cache_lists=args.cache_list)


if __name__ == "__main__":
    raise SystemExit(cli())
