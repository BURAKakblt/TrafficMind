"""Rebuild (or verify) basic_intersection.net.xml from its netconvert sources.

    .venv/bin/python -m simulation.build_network          # regenerate net.xml
    .venv/bin/python -m simulation.build_network --check  # verify it is current
"""

from __future__ import annotations

import argparse
import os
import re
import subprocess
import sys
import tempfile
from pathlib import Path
from typing import Sequence

from simulation.run_simulation import PROJECT_ROOT, _sumo_binary, sumo_executable_name


NETWORK_DIR = PROJECT_ROOT / "simulation" / "networks"
NETCONVERT_CONFIG = NETWORK_DIR / "basic_intersection.netccfg"
NETWORK_FILE = NETWORK_DIR / "basic_intersection.net.xml"
TIMEOUT_S = 30

# netconvert prefixes its output with a comment holding a timestamp and the
# output path; everything after it is deterministic.
_HEADER = re.compile(r"<!-- generated on .*?-->\s*", re.DOTALL)


def _netconvert() -> Path:
    binary = Path(_sumo_binary(False)).resolve()
    netconvert = binary.parent / sumo_executable_name("netconvert")
    if not netconvert.is_file():
        raise FileNotFoundError(f"netconvert not found next to {binary}")
    return netconvert


def build(output: Path = NETWORK_FILE) -> Path:
    netconvert = _netconvert()
    env = dict(os.environ, SUMO_HOME=str(netconvert.parent.parent))
    subprocess.run(
        [str(netconvert), "-c", NETCONVERT_CONFIG.name, "--output-file", str(output)],
        cwd=NETWORK_DIR, env=env, check=True, timeout=TIMEOUT_S,
        stdout=subprocess.DEVNULL, stderr=subprocess.PIPE, text=True,
    )
    return output


def network_body(path: Path) -> str:
    return _HEADER.sub("", path.read_text(encoding="utf-8"), count=1)


def is_up_to_date() -> bool:
    with tempfile.TemporaryDirectory() as tmp:
        fresh = build(Path(tmp) / "check.net.xml")
        return network_body(fresh) == network_body(NETWORK_FILE)


def main(argv: Sequence[str] | None = None) -> int:
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--check", action="store_true", help="only verify the checked-in net.xml")
    args = parser.parse_args(argv)
    if args.check:
        if is_up_to_date():
            print(f"{NETWORK_FILE.name} matches its sources")
            return 0
        print(f"{NETWORK_FILE.name} is out of date; run without --check", file=sys.stderr)
        return 1
    print(f"wrote {build()}")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
