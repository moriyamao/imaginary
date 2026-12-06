"""Summarize the frozen official report without opening or scoring test data."""
import json
from hashlib import sha256
from pathlib import Path


def main() -> None:
    ml = Path(__file__).resolve().parent
    report = json.loads((ml / "evaluation.json").read_text(encoding="utf-8"))
    artifact = ml / "artifacts" / "model.joblib"
    if sha256(artifact.read_bytes()).hexdigest() != report["model_sha256"]:
        raise ValueError("The frozen report does not match this artifact.")
    print(json.dumps({key: report[key] for key in (
        "candidate", "validation", "official_test", "ship_threshold", "meets_threshold",
    )}, indent=2))
    print("Per-class precision, recall, counts and confusion matrix: ml/evaluation.json")


if __name__ == "__main__":
    main()
