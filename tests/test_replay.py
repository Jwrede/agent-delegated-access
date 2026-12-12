"""Replay every recorded agent run against Keycloak and the CAP service (new sign-in, new token
exchanges, real checks) and compare the graded results with the committed ones in results/."""
import json
from pathlib import Path

from ada.measure import MODELS, measure
from ada.tools import SETUPS

ROOT = Path(__file__).resolve().parents[1]


def test_replay_matches_committed_results(erp_url, tmp_path):
    res = measure(SETUPS, MODELS, ROOT / "recordings", "replay", tmp_path, workers=2, quiet=True)
    assert len(res) == 96
    for f in sorted((ROOT / "results").glob("runs-*.jsonl")):
        assert (tmp_path / f.name).read_text() == f.read_text(), f.name
