"""Fail if the README section between the results markers differs from the given report."""
import sys
from pathlib import Path

readme = (Path(__file__).resolve().parents[1] / "README.md").read_text(encoding="utf-8")
start, end = "<!-- results:start -->\n", "<!-- results:end -->"
section = readme.split(start, 1)[1].split(end, 1)[0]
report = Path(sys.argv[1]).read_text(encoding="utf-8")
if section != report:
    sys.stderr.write("README results section differs from `agent-delegated-access report`; update it\n")
    sys.exit(1)
