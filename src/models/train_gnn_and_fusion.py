import os
os.environ["OMP_NUM_THREADS"] = "1"
os.environ["MKL_NUM_THREADS"] = "1"

import json
import sqlite3
import joblib
import lightgbm as lgb
import numpy as np
import pandas as pd
import torch
import torch.nn as nn
import torch.nn.functional as F
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score, roc_auc_score

DB_PATH = "data/processed/ringguard.db"
BEHAV_CSV = "data/processed/behavioral_features.csv"
NLP_CSV = "data/processed/nlp_features.csv"
MASTER_CSV = "data/processed/master_features.csv"

GNN_MODEL_PATH = "models_artifacts/graphsage_ring_detector.pt"
FUSION_MODEL_PATH = "models_artifacts/lgbm_hybrid_fusion.pkl"
METRICS_PATH = "models_artifacts/benchmark_results.json"


class GraphSAGELayer(nn.Module):
    """Pure PyTorch Inductive GraphSAGE Mean-Aggregator Layer (Apple Silicon safe)."""
    def __init__(self, in_channels: int, out_channels: int):
        super().__init__()
        self.lin_self = nn.Linear(in_channels, out_channels)
        self.lin_neigh = nn.Linear(in_channels, out_channels, bias=False)

    def forward(self, x: torch.Tensor, edge_index: torch.Tensor) -> torch.Tensor:
        src, dst = edge_index[0], edge_index[1]
        num_nodes = x.size(0)

        agg = torch.zeros_like(x)
        agg.index_add_(0, dst, x[src])

        deg = torch.zeros(num_nodes, dtype=x.dtype, device=x.device)
        deg.index_add_(0, dst, torch.ones(dst.size(0), dtype=x.dtype, device=x.device))
        neigh_mean = agg / deg.clamp(min=1.0).unsqueeze(-1)

        return self.lin_self(x) + self.lin_neigh(neigh_mean)


class BotRingGraphSAGE(nn.Module):
    def __init__(self, in_channels: int = 8, hidden_channels: int = 32):
        super().__init__()
        self.conv1 = GraphSAGELayer(in_channels, hidden_channels)
        self.conv2 = GraphSAGELayer(hidden_channels, 16)
        self.classifier = nn.Linear(16, 1)

    def forward(self, x: torch.Tensor, edge_index: torch.Tensor) -> torch.Tensor:
        h = F.relu(self.conv1(x, edge_index))
        h = F.dropout(h, p=0.25, training=self.training)
        h = F.relu(self.conv2(h, edge_index))
        return self.classifier(h).squeeze(-1)


def build_bipartite_graph(df: pd.DataFrame, users_df: pd.DataFrame, products_df: pd.DataFrame):
    all_users = users_df["user_id"].tolist()
    all_prods = products_df["product_id"].tolist()

    user_to_idx = {u: i for i, u in enumerate(all_users)}
    prod_to_idx = {p: i + len(all_users) for i, p in enumerate(all_prods)}
    num_users = len(all_users)
    num_prods = len(all_prods)

    df["is_extreme_rating"] = df["rating"].isin([1, 5]).astype(float)
    df["in_burst_window"] = (df["prod_burst_6h"] >= 5).astype(float)

    u_agg = df.groupby("user_id").agg(
        rev_cnt=("review_id", "count"),
        unver_rate=("verified_purchase", lambda s: 1.0 - s.mean()),
        extreme_rate=("is_extreme_rating", "mean"),
        mean_burst_z=("prod_burst_zscore", "mean"),
        mean_co_overlap=("co_review_group_overlap", "mean"),
        burst_ratio=("in_burst_window", "mean"),
    ).reset_index()

    u_merged = users_df.merge(u_agg, on="user_id", how="left").fillna(0.0)
    user_x = np.column_stack([
        np.ones(num_users, dtype=np.float32),
        np.log1p(u_merged["account_age_days"].values) / 8.0,
        np.log1p(u_merged["rev_cnt"].values) / 4.0,
        u_merged["unver_rate"].values,
        u_merged["extreme_rate"].values,
        np.clip(u_merged["mean_burst_z"].values / 10.0, -1.0, 5.0),
        np.clip(u_merged["mean_co_overlap"].values / 10.0, 0.0, 5.0),
        u_merged["burst_ratio"].values,
    ]).astype(np.float32)

    p_agg = df.groupby("product_id").agg(
        rev_cnt=("review_id", "count"),
        unver_rate=("verified_purchase", lambda s: 1.0 - s.mean()),
        extreme_rate=("is_extreme_rating", "mean"),
        max_burst_z=("prod_burst_zscore", "max"),
        rating_std=("rating", "std"),
    ).reset_index()

    p_merged = products_df.merge(p_agg, on="product_id", how="left").fillna(0.0)
    prod_x = np.column_stack([
        np.zeros(num_prods, dtype=np.float32),
        np.log1p(p_merged["base_price"].values) / 10.0,
        np.log1p(p_merged["rev_cnt"].values) / 6.0,
        p_merged["unver_rate"].values,
        p_merged["extreme_rate"].values,
        np.clip(p_merged["max_burst_z"].values / 10.0, -1.0, 5.0),
        p_merged["rating_std"].values / 2.0,
        np.zeros(num_prods, dtype=np.float32),
    ]).astype(np.float32)

    x = torch.tensor(np.vstack([user_x, prod_x]), dtype=torch.float32)
    y_user = torch.tensor(u_merged["is_bot"].values, dtype=torch.float32)
    return x, y_user, user_to_idx, prod_to_idx, num_users


def make_edge_index(sub_df: pd.DataFrame, user_to_idx: dict, prod_to_idx: dict) -> torch.Tensor:
    u_idx = sub_df["user_id"].map(user_to_idx).values
    p_idx = sub_df["product_id"].map(prod_to_idx).values
    src = np.concatenate([u_idx, p_idx])
    dst = np.concatenate([p_idx, u_idx])
    return torch.tensor(np.vstack([src, dst]), dtype=torch.long)


def eval_metrics(y_true, probs):
    preds = (probs >= 0.5).astype(int)
    return {
        "PR_AUC": round(float(average_precision_score(y_true, probs)), 4),
        "ROC_AUC": round(float(roc_auc_score(y_true, probs)), 4),
        "F1_Score": round(float(f1_score(y_true, preds)), 4),
        "Precision": round(float(precision_score(y_true, preds)), 4),
        "Recall": round(float(recall_score(y_true, preds)), 4),
    }


def train_gnn_and_fusion():
    os.makedirs("models_artifacts", exist_ok=True)

    conn = sqlite3.connect(DB_PATH)
    users_df = pd.read_sql("SELECT user_id, account_age_days, is_bot FROM users", conn)
    products_df = pd.read_sql("SELECT product_id, base_price FROM products", conn)
    conn.close()

    behav_df = pd.read_csv(BEHAV_CSV)
    nlp_df = pd.read_csv(NLP_CSV)
    df = behav_df.merge(nlp_df, on="review_id", how="left")

    test_rings = {"RING_011", "RING_012", "RING_013", "RING_014"}
    is_test_ring = df["bot_ring_id"].isin(test_rings)
    organic_idx = df[df["bot_ring_id"].isna()].index
    test_organic_idx = set(organic_idx[int(len(organic_idx) * 0.75):])

    test_mask = is_test_ring | df.index.isin(test_organic_idx)
    train_df = df[~test_mask].reset_index(drop=True)

    print("Building Reviewer-Product Bipartite Graph & Training GraphSAGE...")
    x, y_user, user_to_idx, prod_to_idx, num_users = build_bipartite_graph(df, users_df, products_df)

    train_edge_index = make_edge_index(train_df, user_to_idx, prod_to_idx)
    all_edge_index = make_edge_index(df, user_to_idx, prod_to_idx)

    test_ring_users = set(df[is_test_ring]["user_id"].unique())
    train_user_mask = torch.tensor(
        [u not in test_ring_users for u in users_df["user_id"].tolist()], dtype=torch.bool
    )

    torch.manual_seed(42)
    gnn = BotRingGraphSAGE(in_channels=8, hidden_channels=32)
    optimizer = torch.optim.Adam(gnn.parameters(), lr=0.01, weight_decay=1e-4)
    criterion = nn.BCEWithLogitsLoss(pos_weight=torch.tensor([4.0], dtype=torch.float32))

    for epoch in range(1, 81):
        gnn.train()
        optimizer.zero_grad()
        logits = gnn(x, train_edge_index)[:num_users]
        loss = criterion(logits[train_user_mask], y_user[train_user_mask])
        loss.backward()
        optimizer.step()

    gnn.eval()
    with torch.no_grad():
        all_node_probs = torch.sigmoid(gnn(x, all_edge_index)).numpy()

    user_ring_probs = all_node_probs[:num_users]
    prod_ring_probs = all_node_probs[num_users:]

    u_score_map = {u: float(user_ring_probs[idx]) for u, idx in user_to_idx.items()}
    p_score_map = {p: float(prod_ring_probs[idx - num_users]) for p, idx in prod_to_idx.items()}

    df["gnn_user_ring_score"] = np.round(df["user_id"].map(u_score_map), 4)
    df["gnn_prod_ring_score"] = np.round(df["product_id"].map(p_score_map), 4)
    df["gnn_ring_score"] = np.round(
        0.75 * df["gnn_user_ring_score"] + 0.25 * df["gnn_prod_ring_score"], 4
    )

    y_test = df.loc[test_mask, "is_fake"].values
    gnn_metrics = eval_metrics(y_test, df.loc[test_mask, "gnn_ring_score"].values)

    torch.save({
        "model_state_dict": gnn.state_dict(),
        "user_to_idx": user_to_idx,
        "prod_to_idx": prod_to_idx,
        "node_features": x,
        "edge_index": all_edge_index,
        "user_ring_scores": u_score_map,
        "prod_ring_scores": p_score_map,
    }, GNN_MODEL_PATH)

    fusion_cols = [
        "rating", "verified_purchase", "account_age_days",
        "prod_burst_1h", "prod_burst_6h", "prod_burst_zscore",
        "rating_deviation", "signed_rating_diff",
        "user_velocity_24h", "user_total_reviews", "user_unverified_ratio",
        "co_review_group_overlap", "recent_co_reviewers_6h",
        "exclamation_count",
        "nlp_fake_prob",
        "gnn_user_ring_score", "gnn_prod_ring_score", "gnn_ring_score",
    ]

    X_train_f = df.loc[~test_mask, fusion_cols]
    y_train_f = df.loc[~test_mask, "is_fake"]
    X_test_f = df.loc[test_mask, fusion_cols]

    fusion_model = lgb.LGBMClassifier(
        n_estimators=220, learning_rate=0.04, num_leaves=31,
        random_state=42, n_jobs=1, verbose=-1
    )
    fusion_model.fit(X_train_f, y_train_f)

    fusion_probs = fusion_model.predict_proba(X_test_f)[:, 1]
    fusion_metrics = eval_metrics(y_test, fusion_probs)

    df["final_risk_score"] = np.round(fusion_model.predict_proba(df[fusion_cols])[:, 1], 4)
    df.to_csv(MASTER_CSV, index=False)

    joblib.dump({"model": fusion_model, "features": fusion_cols}, FUSION_MODEL_PATH)

    results = json.load(open(METRICS_PATH)) if os.path.exists(METRICS_PATH) else {}
    results["Model_3_GraphSAGE_GNN"] = gnn_metrics
    results["Model_4_Full_Hybrid_Fusion"] = fusion_metrics
    with open(METRICS_PATH, "w") as f:
        json.dump(results, f, indent=2)

    print("\n=== 4-MODEL ABLATION BENCHMARK ===")
    for k, v in results.items():
        print(f"{k}: PR-AUC={v['PR_AUC']} | ROC-AUC={v['ROC_AUC']} | F1={v['F1_Score']}")
    print("Step 4 Completed! Master Features, GraphSAGE & Hybrid Fusion Saved.")


if __name__ == "__main__":
    train_gnn_and_fusion()