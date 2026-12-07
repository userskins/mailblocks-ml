"""Human-readable, measured experiment results; no external reporting service required."""

import csv
from pathlib import Path


def write_experiment_report(result: dict, directory: Path) -> None:
    fields = ["model", "cv_macro_f1_mean", "cv_macro_f1_std", "oof_accuracy", "fit_seconds"]
    with (directory / "comparison.csv").open("w", encoding="utf-8", newline="") as handle:
        writer = csv.DictWriter(handle, fieldnames=fields)
        writer.writeheader()
        for name, metrics in result["experiments"].items():
            writer.writerow(
                dict(
                    zip(
                        fields,
                        [
                            name,
                            metrics["cv_macro_f1_mean"],
                            metrics["cv_macro_f1_std"],
                            metrics["validation"]["accuracy"],
                            metrics["fit_seconds"],
                        ],
                    )
                )
            )
    lines = [
        "# Результаты экспериментов",
        "",
        "Автоматически сформировано реальным запуском `python -m mailblocks.train`.",
        "",
        f"Данные: **{result['data_kind']}**, {result['dataset']['rows']} блоков, "
        f"{result['dataset']['groups']} групп. SHA-256: `{result['data_sha256']}`.",
        "",
        "Три одинаковых групповых фолда для всех шести конфигураций: **18 обучений**. "
        "Векторизатор обучается заново внутри каждого фолда. "
        "Test отделён до экспериментов и не участвует в выборе.",
        "",
        "| Модель | CV macro-F1, среднее ± SD | OOF accuracy | Обучение 3 фолдов, с |",
        "| --- | ---: | ---: | ---: |",
    ]
    for name, metrics in result["experiments"].items():
        lines.append(
            f"| `{name}` | {metrics['cv_macro_f1_mean']:.4f} ± "
            f"{metrics['cv_macro_f1_std']:.4f} | {metrics['validation']['accuracy']:.4f} "
            f"| {metrics['fit_seconds']:.3f} |"
        )
    lines += [
        "",
        "SD описывает разброс между тремя фолдами; это не доверительный интервал. "
        "OOF — предсказания для каждой development-записи моделью, которая её не обучала.",
        "",
        "Серии: S1 — выбор алгоритма; S2 — слова против слов + биграмм; "
        "S3 — C=1/4 и alpha=0.2/1. Переиспользуются одинаковые конфигурации и фолды.",
        "",
        f"Выбран **`{result['selected_model']}`** по среднему CV macro-F1 и обучен заново "
        "на всём development. Одна итоговая оценка на test: "
        f"**macro-F1 {result['test']['macro_f1']:.4f}**, "
        f"accuracy {result['test']['accuracy']:.4f}.",
        "",
        "| Класс | Precision | Recall | F1 | Support |",
        "| --- | ---: | ---: | ---: | ---: |",
    ]
    for label in result["labels"]:
        m = result["test"]["per_class"][label]
        lines.append(
            f"| {label} | {m['precision']:.4f} | {m['recall']:.4f} | "
            f"{m['f1-score']:.4f} | {int(m['support'])} |"
        )
    lines += [
        "",
        "Матрица ошибок (строки — истинный класс, столбцы — предсказание):",
        "",
        "| | " + " | ".join(result["labels"]) + " |",
        "| --- | " + " | ".join(["---:"] * len(result["labels"])) + " |",
    ]
    for label, row in zip(result["labels"], result["test"]["confusion_matrix"]):
        lines.append(f"| {label} | " + " | ".join(map(str, row)) + " |")
    lines += [
        "",
        "Идентификаторы всех тестовых предсказаний, состав групп, параметры, "
        "версии среды, хеш артефакта и задержка CPU находятся в `metrics.json`.",
        "",
        "**Ограничение:** синтетические данные не подтверждают качество на рабочих рассылках. "
        "Всего восемь независимых семейств; для практического вывода нужен новый размеченный корпус.",
        "",
    ]
    (directory / "experiments.md").write_text("\n".join(lines), encoding="utf-8")
