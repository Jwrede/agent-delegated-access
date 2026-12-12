"""Write the output of `agent-delegated-access report` between the results markers in README.md."""
import subprocess
import sys
from pathlib import Path

p = Path(__file__).resolve().parents[1] / "README.md"
readme = p.read_text(encoding="utf-8")
start, end = "<!-- results:start -->\n", "<!-- results:end -->"
report = subprocess.run([sys.executable, "-m", "ada.cli", "report"], capture_output=True, text=True, check=True).stdout
head, rest = readme.split(start, 1)
p.write_text(head + start + report + end + rest.split(end, 1)[1], encoding="utf-8")
