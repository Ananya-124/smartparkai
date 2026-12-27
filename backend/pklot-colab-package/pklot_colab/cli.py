"""Standalone training and evaluation CLI for the prepared PKLot segmentation set."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .reporting import collect_training, evaluate_model


def resolved_dataset_yaml(data: Path) -> Path:
    """Write a runtime YAML with an absolute dataset root, independent of cwd."""
    source = data / "data.yaml"
    config = json.loads(source.read_text(encoding="utf-8"))
    config["path"] = str(data.resolve())
    target = data / "colab-data.yaml"
    target.write_text(json.dumps(config, indent=2), encoding="utf-8")
    return target


def load_model(weights: Path):
    if not weights.is_file():
        raise FileNotFoundError(f"Weights file not found: {weights}")
    from ultralytics import YOLO

    model = YOLO(str(weights.resolve()))
    if model.task != "segment":
        raise ValueError(f"Expected YOLO segmentation weights, got {model.task!r}")
    return model


def train(args):
    data = Path(args.data).resolve()
    if not (data / "data.yaml").is_file():
        raise FileNotFoundError(f"Dataset YAML not found: {data / 'data.yaml'}")
    yaml = resolved_dataset_yaml(data)
    model = load_model(Path(args.weights))
    model.train(
        data=str(yaml), epochs=args.epochs, imgsz=args.imgsz, device=args.device,
        batch=args.batch, seed=args.seed, deterministic=True,
        patience=args.patience, project=str(Path(args.project).resolve()),
        name=args.name, exist_ok=False, save=True,
    )
    collect_training(model, args)
    print(f"Best checkpoint: {model.trainer.best}")
    print(f"Training run: {model.trainer.save_dir}")


def evaluate(args):
    data = Path(args.data).resolve()
    if not (data / "data.yaml").is_file():
        raise FileNotFoundError(f"Dataset YAML not found: {data / 'data.yaml'}")
    model = load_model(Path(args.weights))
    args.data_yaml = str(resolved_dataset_yaml(data))
    result = evaluate_model(model, args)
    print(f"Metrics: {Path(args.report_dir).resolve() / 'metrics.json'}")
    print(result)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    commands = parser.add_subparsers(dest="command", required=True)
    train_parser = commands.add_parser("train", help="Train YOLO11n-seg on the train split")
    train_parser.add_argument("--data", required=True, help="Prepared dataset directory")
    train_parser.add_argument("--weights", required=True, help="Local pretrained segmentation .pt file")
    train_parser.add_argument("--device", default="0")
    train_parser.add_argument("--epochs", type=int, default=100)
    train_parser.add_argument("--patience", type=int, default=100,
                              help="Early-stop after this many epochs without validation improvement")
    train_parser.add_argument("--imgsz", type=int, default=640)
    train_parser.add_argument("--batch", type=int, default=8)
    train_parser.add_argument("--seed", type=int, default=42)
    train_parser.add_argument("--project", default="runs/pklot")
    train_parser.add_argument("--name", required=True)
    train_parser.set_defaults(func=train)

    eval_parser = commands.add_parser("evaluate", help="Evaluate only val or test")
    eval_parser.add_argument("--data", required=True, help="Prepared dataset directory")
    eval_parser.add_argument("--weights", required=True, help="Trained segmentation .pt file")
    eval_parser.add_argument("--device", default="0")
    eval_parser.add_argument("--split", choices=("val", "test"), required=True)
    eval_parser.add_argument("--report-dir", required=True)
    eval_parser.add_argument("--examples", type=int, default=12)
    eval_parser.set_defaults(func=evaluate)
    args = parser.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()
