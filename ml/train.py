import os

import mlflow
import numpy as np
import pandas as pd
from mlflow import MlflowClient
from mlflow.models import infer_signature
from sklearn.compose import ColumnTransformer
from sklearn.linear_model import LogisticRegression
from sklearn.metrics import accuracy_score, roc_auc_score
from sklearn.model_selection import train_test_split
from sklearn.pipeline import Pipeline
from sklearn.preprocessing import OneHotEncoder, StandardScaler

MODEL = "netq-drop"
CAT = ["region", "operator"]
NUM = ["latency_ms", "throughput"]


def generate(n=50_000, seed=42):
    rng = np.random.default_rng(seed)
    df = pd.DataFrame({
        "timestamp": pd.Timestamp("2026-01-01")
        + pd.to_timedelta(rng.integers(0, 30 * 86400, n), unit="s"),
        "region": rng.choice(["cairo", "alex", "delta", "upper"], n),
        "operator": rng.choice(["op_a", "op_b", "op_c"], n),
        "latency_ms": rng.gamma(2.0, 40.0, n).round(1),
        "throughput": rng.lognormal(2.5, 0.7, n).round(2),
    })
    # Drops are more likely with high latency and low throughput.
    z = (-3.0 + 0.02 * df.latency_ms - 0.08 * df.throughput
         + 0.6 * (df.region == "upper") + 0.4 * (df.operator == "op_c"))
    df["dropped"] = (rng.random(n) < 1 / (1 + np.exp(-z))).astype(int)
    return df


def main():
    mlflow.set_tracking_uri(os.getenv("MLFLOW_TRACKING_URI", "http://localhost:5000"))
    mlflow.set_experiment("network-quality")
    seed = int(os.getenv("DATA_SEED", "42"))
    c = float(os.getenv("MODEL_C", "1.0"))

    df = generate(seed=seed)
    X, y = df[CAT + NUM], df["dropped"]
    X_tr, X_te, y_tr, y_te = train_test_split(
        X, y, test_size=0.2, random_state=1, stratify=y)
    model = Pipeline([
        ("prep", ColumnTransformer([
            ("cat", OneHotEncoder(handle_unknown="ignore"), CAT),
            ("num", StandardScaler(), NUM)])),
        ("clf", LogisticRegression(C=c, max_iter=1000)),
    ]).fit(X_tr, y_tr)
    auc = roc_auc_score(y_te, model.predict_proba(X_te)[:, 1])

    stats = {
        "sessions": len(df),
        "drop_rate": float(df.dropped.mean()),
        "drop_rate_by_region": df.groupby("region").dropped.mean().to_dict(),
        "drop_rate_by_operator": df.groupby("operator").dropped.mean().to_dict(),
    }

    client = MlflowClient()
    with mlflow.start_run():
        mlflow.log_params({"C": c, "rows": len(df), "seed": seed})
        mlflow.log_metrics({"auc": auc,
                            "accuracy": accuracy_score(y_te, model.predict(X_te))})
        mlflow.log_dict(stats, "stats.json")
        info = mlflow.sklearn.log_model(
            model, name="model", registered_model_name=MODEL,
            signature=infer_signature(X_tr, model.predict(X_tr)),
            serialization_format="cloudpickle")
    new = info.registered_model_version

    # Compare champion and challenger on the SAME test data.
    try:
        champion = mlflow.sklearn.load_model(f"models:/{MODEL}@champion")
        best = roc_auc_score(y_te, champion.predict_proba(X_te)[:, 1])
    except mlflow.exceptions.MlflowException as e:
        if e.error_code not in ("RESOURCE_DOES_NOT_EXIST", "INVALID_PARAMETER_VALUE"):
            raise
        best = 0.0
    if auc > best + 0.001:
        client.set_registered_model_alias(MODEL, "champion", new)
        print(f"PROMOTED v{new}: auc={auc:.4f} (previous {best:.4f})")
    else:
        print(f"KEPT champion: new auc={auc:.4f}, champion={best:.4f}")


if __name__ == "__main__":
    main()
