"""Train and evaluate the local Doubt Subject ML classifier."""

from pathlib import Path
import sys

BASE_DIR = Path(__file__).resolve().parent.parent
sys.path.insert(0, str(BASE_DIR))

from core.ml_classifier import train_doubt_classifier  # noqa: E402

if __name__ == "__main__":
    info = train_doubt_classifier()
    print(f"Trained Doubt Subject Classifier on {info['samples']} samples")
    print(f"Holdout Accuracy: {info['accuracy'] * 100:.1f}%")
    print(f"Classes ({len(info['classes'])}): {', '.join(info['classes'])}")
    print(f"Saved model to: {info['model_path']}")
