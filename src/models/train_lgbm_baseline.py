import json
import os
import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
import shap
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score, roc_auc_score

FEAT_CSV = "data/processed/behavioral_features.csv"
MODEL_PATH = "models_artifacts/lgbm_baseline.pkl"
METRICS_PATH = "models_artifacts/benchmark_results.json"

BEHAVIORAL_COLS = [
    "rating",
    "verified_purchase",
    "account_age_days",
    "prod_burst_1h",
    "prod_burst_6h",
    "prod_burst_zscore",
    "rating_deviation",
    "signed_rating_diff",
    "user_velocity_24h",
    "user_total_reviews",
    "user_unverified_ratio",
    "co_review_group_overlap",
    "recent_co_reviewers_6h",
    "review_char_len",
    "exclamation_count",
]


def train_baseline():
    os.makedirs("models_artifacts", exist_ok=True)
    df = pd.read_csv(FEAT_CSV)

    # Ring-aware & time-aware split (hold out 4 unseen bot rings + last 25% of organic reviews)
    test_rings = {"RING_011", "RING_012", "RING_013", "RING_014"}
    is_test_ring = df["bot_ring_id"].isin(test_rings)

    organic_idx = df[df["bot_ring_id"].isna()].index
    split_point = int(len(organic_idx) * 0.75)
    test_organic_idx = set(organic_idx[split_point:])

    test_mask = is_test_ring | df.index.isin(test_organic_idx)
    train_df = df[~test_mask].reset_index(drop=True)
    test_df = df[test_mask].reset_index(drop=True)

    X_train, y_train = train_df[BEHAVIORAL_COLS], train_df["is_fake"]
    X_test, y_test = test_df[BEHAVIORAL_COLS], test_df["is_fake"]

    model = lgb.LGBMClassifier(
        n_estimators=200,
        learning_rate=0.05,
        num_leaves=31,
        subsample_for_bin=50000,
        random_state=42,
        n_jobs=2,
        verbose=-1,
    )
    model.fit(X_train, y_train)

    probs = model.predict_proba(X_test)[:, 1]
    preds = (probs >= 0.5).astype(int)

    metrics = {
        "PR_AUC": round(float(average_precision_score(y_test, probs)), 4),
        "ROC_AUC": round(float(roc_auc_score(y_test, probs)), 4),
        "F1_Score": round(float(f1_score(y_test, preds)), 4),
        "Precision": round(float(precision_score(y_test, preds)), 4),
        "Recall": round(float(recall_score(y_test, preds)), 4),
    }

    # SHAP feature importance
    explainer = shap.TreeExplainer(model)
    shap_vals = explainer.shap_values(X_test)
    if isinstance(shap_vals, list):
        shap_vals = shap_vals[1]
    mean_abs_shap = np.abs(shap_vals).mean(axis=0)
    top_features = sorted(zip(BEHAVIORAL_COLS, mean_abs_shap), key=lambda x: x[1], reverse=True)[:5]

    joblib.dump({"model": model, "features": BEHAVIORAL_COLS}, MODEL_PATH)

    results = {"Model_1_LightGBM_Baseline": metrics}
    with open(METRICS_PATH, "w") as f:
        json.dump(results, f, indent=2)

    print("=== Model 1: LightGBM Behavioral Baseline (Unseen Bot Rings Test) ===")
    print(f"Train Rows: {len(train_df):,} | Test Rows: {len(test_df):,}")
    for k, v in metrics.items():
        print(f"  {k:<10}: {v}")
    print("\nTop 5 Behavioral Signals (SHAP Importance):")
    for feat, val in top_features:
        print(f"  - {feat:<25}: {val:.4f}")


if __name__ == "__main__":
    train_baseline()
