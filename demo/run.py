"""Run the bundled demo on the real engine (the same as `plumbdoctor demo`).

Kept as a script so it also works from a source checkout without installing.
Exit 0 when the proposed repair is verified in simulation.
"""
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from plumbdoctor.cli import main  # noqa: E402

sys.exit(main(["demo", *sys.argv[1:]]))
