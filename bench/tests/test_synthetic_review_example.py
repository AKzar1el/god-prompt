"""Exercise the documented no-provider review and packaging workflow."""

import json
import subprocess
import sys
from pathlib import Path
from zipfile import ZipFile

from godprompt_bench.pack import pack_public_evidence
from godprompt_bench.review import review_result


BENCH = Path(__file__).resolve().parents[1]
EXAMPLE = BENCH / "examples" / "synthetic-review"
PUBLIC_FILES = {"manifest.json", "scores.csv", "summary.json"}


def test_synthetic_example_is_reviewable_and_explicitly_not_evidence(tmp_path):
    assert {path.name for path in EXAMPLE.iterdir()} == PUBLIC_FILES
    manifest = json.loads((EXAMPLE / "manifest.json").read_text(encoding="utf-8"))
    assert manifest["synthetic_example"] is True
    assert manifest["model_execution_performed"] is False
    assert manifest["actual_models"] == []
    report = review_result(EXAMPLE)
    assert report["profile"] == "synthetic-example"
    assert report["artifact_consistency"] == "verified"
    assert report["performance_claim_verified"] is False
    assert {"mock_model", "non_full_profile", "missing_actual_model_identity"} <= set(report["cautions"])
    assert report["coverage"]["recorded_samples"] == 8
    pairs = report["within_run_condition_pairs"]
    for key in ("both_pass", "both_fail", "baseline_fail_godprompt_pass", "baseline_pass_godprompt_fail"):
        assert pairs[key] == 1
    assert report["conditions"]["baseline"]["pass_rate"] == report["conditions"]["godprompt"]["pass_rate"] == 0.5

    archive = tmp_path / "synthetic-example.zip"
    receipt = pack_public_evidence(EXAMPLE, archive)
    assert receipt["performance_claim_verified"] is False
    with ZipFile(archive) as packed:
        assert set(packed.namelist()) == PUBLIC_FILES
    result = subprocess.run(
        [sys.executable, "-B", "-m", "godprompt_bench.review", str(archive),
         "--require-public-zip-sha256", receipt["public_zip_sha256"]],
        cwd=BENCH, capture_output=True, text=True, timeout=30, check=True,
    )
    zipped = json.loads(result.stdout)
    assert zipped["public_artifact_sha256"] == report["public_artifact_sha256"]
    assert zipped["performance_claim_verified"] is False
