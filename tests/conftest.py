from pathlib import Path

import pytest

from mailblocks.train import train


@pytest.fixture(scope="session")
def model_bundle(tmp_path_factory):
    root = Path(__file__).resolve().parents[1]
    output = tmp_path_factory.mktemp("trained")
    model = output / "block_classifier.joblib"
    report = train(root / "data/demo/blocks.jsonl", model, output / "metrics.json")
    return model, report
