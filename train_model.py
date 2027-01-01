"""Train and evaluate the Predifix AI Random Forest failure-prediction model."""
from datetime import datetime, timezone
from pathlib import Path
import joblib
import pandas as pd
from sklearn.ensemble import RandomForestClassifier
from sklearn.metrics import (
    accuracy_score,
    classification_report,
    confusion_matrix,
    f1_score,
    precision_score,
    recall_score,
    roc_auc_score,
)
from sklearn.model_selection import train_test_split

ROOT = Path(__file__).resolve().parent
DATA = ROOT / "data" / "training_data.csv"
OUT = ROOT / "models" / "maintenance_model.joblib"
FEATURES = ["temperature", "vibration", "pressure", "runtime_hours"]


def main():
    df = pd.read_csv(DATA)
    X, y = df[FEATURES], df["failure_within_72h"]
    X_train, X_test, y_train, y_test = train_test_split(
        X, y, test_size=0.25, random_state=42, stratify=y
    )
    model = RandomForestClassifier(
        n_estimators=200,
        max_depth=8,
        min_samples_leaf=2,
        class_weight="balanced",
        random_state=42,
    )
    model.fit(X_train, y_train)
    predictions = model.predict(X_test)
    probabilities = model.predict_proba(X_test)[:, 1]

    cm = confusion_matrix(y_test, predictions)
    metrics = {
        "model_name": "RandomForestClassifier",
        "accuracy": round(float(accuracy_score(y_test, predictions)) * 100, 1),
        "precision": round(float(precision_score(y_test, predictions, zero_division=0)) * 100, 1),
        "recall": round(float(recall_score(y_test, predictions, zero_division=0)) * 100, 1),
        "f1_score": round(float(f1_score(y_test, predictions, zero_division=0)) * 100, 1),
        "roc_auc": round(float(roc_auc_score(y_test, probabilities)) * 100, 1),
        "train_samples": int(len(X_train)),
        "test_samples": int(len(X_test)),
        "confusion_matrix": {
            "tn": int(cm[0][0]),
            "fp": int(cm[0][1]),
            "fn": int(cm[1][0]),
            "tp": int(cm[1][1]),
        },
        "target_accuracy": 95.0,
    }

    feature_importances = {
        feat: round(float(imp) * 100, 1)
        for feat, imp in zip(FEATURES, model.feature_importances_)
    }

    healthy = df[df["failure_within_72h"] == 0][FEATURES]
    failing = df[df["failure_within_72h"] == 1][FEATURES]
    feature_stats = {
        feat: {
            "healthy_mean": round(float(healthy[feat].mean()), 2),
            "failing_mean": round(float(failing[feat].mean()), 2),
            "overall_std": round(float(df[feat].std()) or 1.0, 2),
        }
        for feat in FEATURES
    }

    print("Evaluated test accuracy:", metrics["accuracy"], "%")
    print("Evaluated ROC-AUC:", metrics["roc_auc"], "%")
    print(classification_report(y_test, predictions, zero_division=0))

    OUT.parent.mkdir(exist_ok=True)
    bundle = {
        "model": model,
        "features": FEATURES,
        "metrics": metrics,
        "feature_importances": feature_importances,
        "feature_stats": feature_stats,
        "trained_at": datetime.now(timezone.utc).strftime("%Y-%m-%d %H:%M UTC"),
    }
    joblib.dump(bundle, OUT)
    print(f"Saved model bundle to {OUT}")


if __name__ == "__main__":
    main()
