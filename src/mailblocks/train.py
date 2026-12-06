import argparse
import hashlib
import importlib.metadata
import json
import platform
import time
from pathlib import Path

import joblib
import numpy as np
from sklearn.dummy import DummyClassifier
from sklearn.feature_extraction.text import TfidfVectorizer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, classification_report, confusion_matrix, f1_score
from sklearn.model_selection import GroupShuffleSplit
from sklearn.naive_bayes import MultinomialNB
from sklearn.pipeline import Pipeline

from mailblocks.schemas import LABELS


def load_data(path: Path) -> list[dict]:
    rows = [
        json.loads(line) for line in path.read_text(encoding="utf-8").splitlines() if line.strip()
    ]
    ids, campaigns, texts = set(), {}, {}
    for row in rows:
        for key in ("id", "campaign_id", "group_id", "text", "label", "provenance"):
            if not isinstance(row.get(key), str) or not row[key].strip():
                raise ValueError(f"Missing nonempty string field: {key}")
        if row["label"] not in LABELS or row["provenance"] not in {"synthetic", "human"}:
            raise ValueError("Invalid label or provenance")
        if row["id"] in ids:
            raise ValueError(f"Duplicate row id: {row['id']}")
        ids.add(row["id"])
        group = row["group_id"]
        campaign = row["campaign_id"]
        if campaign in campaigns and campaigns[campaign] != group:
            raise ValueError("One campaign cannot belong to multiple groups")
        campaigns[campaign] = group
        normalized = " ".join(row["text"].lower().split())
        if normalized in texts and texts[normalized] != (group, row["label"]):
            raise ValueError("Duplicate text crosses groups or has conflicting labels")
        texts[normalized] = (group, row["label"])
    if len(set(r["group_id"] for r in rows)) < 6:
        raise ValueError("At least 6 independent groups are required")
    return rows


def split_data(rows: list[dict], seed: int) -> dict[str, np.ndarray]:
    groups = np.array([r["group_id"] for r in rows])
    labels = np.array([r["label"] for r in rows])
    # Group-level 60/20/20 approximately; sizes vary with group sizes/counts.
    outer = GroupShuffleSplit(n_splits=1, test_size=0.20, random_state=seed)
    trainval, test = next(outer.split(labels, groups=groups))
    inner = GroupShuffleSplit(n_splits=1, test_size=0.25, random_state=seed + 1)
    train_i, val_i = next(inner.split(labels[trainval], groups=groups[trainval]))
    splits = {"train": trainval[train_i], "validation": trainval[val_i], "test": test}
    for name, indices in splits.items():
        if set(labels[indices]) != set(LABELS):
            raise ValueError(f"Split {name} lacks classes; add complete independent groups")
    return splits


def candidates(seed: int) -> dict[str, Pipeline]:
    return {
        "dummy": Pipeline(
            [("tfidf", TfidfVectorizer()), ("clf", DummyClassifier(strategy="most_frequent"))]
        ),
        "word_logreg": Pipeline(
            [
                ("tfidf", TfidfVectorizer(ngram_range=(1, 2), sublinear_tf=True)),
                (
                    "clf",
                    LogisticRegression(
                        C=4.0, max_iter=1500, class_weight="balanced", random_state=seed
                    ),
                ),
            ]
        ),
        "char_nb": Pipeline(
            [
                ("tfidf", TfidfVectorizer(analyzer="char", ngram_range=(3, 5), max_features=40000)),
                ("clf", MultinomialNB(alpha=0.2)),
            ]
        ),
    }


def score(y_true, y_pred) -> dict:
    return {
        "macro_f1": float(
            f1_score(y_true, y_pred, labels=LABELS, average="macro", zero_division=0)
        ),
        "accuracy": float(accuracy_score(y_true, y_pred)),
        "per_class": classification_report(
            y_true, y_pred, labels=LABELS, output_dict=True, zero_division=0
        ),
        "confusion_matrix": confusion_matrix(y_true, y_pred, labels=LABELS).tolist(),
    }


def train(
    data: Path, model: Path, report: Path, seed: int = 42, mlflow_uri: str | None = None
) -> dict:
    rows = load_data(data)
    splits = split_data(rows, seed)
    x = np.array([r["text"] for r in rows])
    y = np.array([r["label"] for r in rows])
    train_i, val_i, test_i = (splits[k] for k in ("train", "validation", "test"))
    experiments = {}
    fitted = candidates(seed)
    for name, pipeline in fitted.items():
        started = time.perf_counter()
        pipeline.fit(x[train_i], y[train_i])
        experiments[name] = {
            "validation": score(y[val_i], pipeline.predict(x[val_i])),
            "fit_seconds": time.perf_counter() - started,
            "parameters": {k: str(v) for k, v in pipeline.get_params().items() if "__" in k},
        }
    winner = max(experiments, key=lambda n: experiments[n]["validation"]["macro_f1"])
    selected = fitted[winner]
    # Test is inspected only after model selection. No refit on validation or test.
    test_metrics = score(y[test_i], selected.predict(x[test_i]))
    selected.predict_proba([x[test_i[0]]])  # warm-up excluded
    latencies = []
    for _ in range(50):
        started = time.perf_counter()
        selected.predict_proba([x[test_i[0]]])
        latencies.append((time.perf_counter() - started) * 1000)
    model.parent.mkdir(parents=True, exist_ok=True)
    report.parent.mkdir(parents=True, exist_ok=True)
    joblib.dump(selected, model, compress=3)
    sha = hashlib.sha256(model.read_bytes()).hexdigest()
    data_kind = (
        "synthetic" if all(r["provenance"] == "synthetic" for r in rows) else "human_or_mixed"
    )
    result = {
        "schema_version": 1,
        "selected_model": winner,
        "seed": seed,
        "data_kind": data_kind,
        "data_sha256": hashlib.sha256(data.read_bytes()).hexdigest(),
        "artifact_sha256": sha,
        "labels": list(LABELS),
        "experiments": experiments,
        "test": test_metrics,
        "splits": {
            name: {
                "rows": len(indices),
                "groups": sorted({rows[i]["group_id"] for i in indices}),
                "ids": [rows[i]["id"] for i in indices],
            }
            for name, indices in splits.items()
        },
        "runtime": {
            "python": platform.python_version(),
            "platform": platform.platform(),
            **{pkg: importlib.metadata.version(pkg) for pkg in ("scikit-learn", "numpy", "joblib")},
        },
        "inference": {
            "unit": "ms",
            "batch_size": 1,
            "repeats": 50,
            "median": float(np.median(latencies)),
            "p95": float(np.percentile(latencies, 95)),
            "scope": "predict_proba, one test paragraph, warm CPU; excludes HTTP",
        },
        "artifact_bytes": model.stat().st_size,
        "limitations": [
            "Synthetic demo scores do not estimate real-world performance.",
            "Confidence values are uncalibrated model probabilities.",
            "No neural generation, email delivery or client compatibility certification.",
        ],
    }
    report.write_text(json.dumps(result, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    metadata = {
        k: result[k]
        for k in (
            "schema_version",
            "selected_model",
            "data_kind",
            "data_sha256",
            "artifact_sha256",
            "runtime",
        )
    }
    model.with_suffix(".json").write_text(
        json.dumps(metadata, ensure_ascii=False, indent=2) + "\n", encoding="utf-8"
    )
    if mlflow_uri:
        import mlflow

        mlflow.set_tracking_uri(mlflow_uri)
        mlflow.set_experiment("mailblocks-ml")
        for name, experiment in experiments.items():
            with mlflow.start_run(run_name=name):
                mlflow.log_params(
                    {
                        "seed": seed,
                        "model": name,
                        "data_kind": data_kind,
                        "data_sha256": result["data_sha256"],
                    }
                )
                mlflow.log_metric("validation_macro_f1", experiment["validation"]["macro_f1"])
                mlflow.log_metric("fit_seconds", experiment["fit_seconds"])
                if name == winner:
                    mlflow.set_tag("selected", "true")
                    mlflow.log_metric("test_macro_f1", test_metrics["macro_f1"])
                    mlflow.log_artifact(str(model))
                    mlflow.log_artifact(str(report))
    return result


def main():
    parser = argparse.ArgumentParser(description="Train and compare email block models")
    parser.add_argument("--data", type=Path, default=Path("data/demo/blocks.jsonl"))
    parser.add_argument("--model", type=Path, default=Path("models/block_classifier.joblib"))
    parser.add_argument("--report", type=Path, default=Path("reports/metrics.json"))
    parser.add_argument("--seed", type=int, default=42)
    parser.add_argument("--mlflow-uri")
    args = parser.parse_args()
    result = train(args.data, args.model, args.report, args.seed, args.mlflow_uri)
    print(
        json.dumps(
            {
                "selected_model": result["selected_model"],
                "test_macro_f1": result["test"]["macro_f1"],
                "data_kind": result["data_kind"],
            },
            ensure_ascii=False,
            indent=2,
        )
    )


if __name__ == "__main__":
    main()
