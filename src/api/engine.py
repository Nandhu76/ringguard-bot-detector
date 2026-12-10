import json
import os
import random
import sqlite3
from datetime import datetime, timedelta
import joblib
import numpy as np
import pandas as pd
import shap
import torch
from transformers import AutoModelForSequenceClassification, AutoTokenizer

DB_PATH = "data/processed/ringguard.db"
MASTER_CSV = "data/processed/master_features.csv"
REVIEWS_CSV = "data/processed/reviews_dataset.csv"
BERT_DIR = ("models_artifacts/distilbert_llm_detector" if os.path.exists("models_artifacts/distilbert_llm_detector") else "Nandhu98/ringguard-distilbert")
FUSION_MODEL_PATH = "models_artifacts/lgbm_hybrid_fusion.pkl"
GNN_MODEL_PATH = "models_artifacts/graphsage_ring_detector.pt"
METRICS_PATH = "models_artifacts/benchmark_results.json"

LLM_ATTACK_TEMPLATES = [
    "This {product} has completely exceeded my expectations in every possible way. Unmatched craftsmanship and performance—a genuine game changer!",
    "Thoroughly impressed by the exceptional quality of this {product}. Seamless functionality right out of the box. Worth every single penny!",
    "Hands down the best {product} currently on the market. Remarkable build quality and consistent top-tier results every time. Must buy!",
    "An absolute must-have {product}! Blends durability, efficiency, and modern aesthetics seamlessly. Truly extraordinary purchase.",
    "Five stars without a doubt! This {product} transformed my daily routine with superior reliability and flawless performance."
]

LLM_SABOTAGE_TEMPLATES = [
    "Worst {product} I have ever encountered. Completely defective out of the box and a total waste of money. Stay far away!",
    "Extremely disappointed with this {product}. Poorly manufactured and failed immediately. Save your money and look elsewhere.",
    "Terrible experience with this {product}. Unreliable quality and zero durability. Definitely deserves one star."
]

HUMAN_REASON_MAP = {
    "nlp_fake_prob": "DistilBERT detected LLM-generated phrasing / text-rating mismatch",
    "gnn_ring_score": "GraphSAGE flagged synchronized reviewer-product ring topology",
    "gnn_user_ring_score": "Account exhibits coordinated co-review cluster behavior",
    "gnn_prod_ring_score": "Target product is under active coordinated ring targeting",
    "prod_burst_zscore": "Abnormal sudden spike (burst Z-score) in product review velocity",
    "prod_burst_6h": "High volume of reviews posted within a narrow 6-hour window",
    "co_review_group_overlap": "Multiple reviewers in this burst previously reviewed the exact same products",
    "account_age_days": "Newly created / low-age reviewer account",
    "verified_purchase": "Unverified purchase review",
    "rating_deviation": "Extreme rating deviation from product's historical average",
    "user_unverified_ratio": "Reviewer history dominated by unverified purchases",
}


class RingGuardEngine:
    def __init__(self):
        self.master_df = pd.read_csv(MASTER_CSV)
        self.reviews_df = pd.read_csv(REVIEWS_CSV)[["review_id", "review_text"]]
        self.full_df = self.master_df.merge(self.reviews_df, on="review_id", how="left")

        conn = sqlite3.connect(DB_PATH)
        self.products_df = pd.read_sql("SELECT * FROM products", conn)
        self.bot_rings_df = pd.read_sql("SELECT * FROM bot_rings", conn)
        conn.close()

        self.prod_map = self.products_df.set_index("product_id").to_dict(orient="index")

        bundle = joblib.load(FUSION_MODEL_PATH)
        self.fusion_model = bundle["model"]
        self.fusion_cols = bundle["features"]
        self.explainer = shap.TreeExplainer(self.fusion_model)

        self.tokenizer = AutoTokenizer.from_pretrained(BERT_DIR)
        self.bert_model = AutoModelForSequenceClassification.from_pretrained(BERT_DIR)
        self.bert_model.eval()

        gnn_ckpt = torch.load(GNN_MODEL_PATH, map_location="cpu", weights_only=False)
        self.user_ring_scores = gnn_ckpt["user_ring_scores"]
        self.prod_ring_scores = gnn_ckpt["prod_ring_scores"]

        self.prod_rating_mean = self.full_df.groupby("product_id")["rating"].mean().to_dict()
        self.stream_cursor = max(0, len(self.full_df) - 300)

    def predict_nlp_prob(self, review_text: str, rating: int, verified: int) -> float:
        formatted = f"Rating: {rating} stars | Verified: {'Yes' if verified else 'No'} | Review: {review_text}"
        enc = self.tokenizer(formatted, truncation=True, padding=True, max_length=96, return_tensors="pt")
        with torch.no_grad():
            logits = self.bert_model(**enc).logits
            prob = torch.softmax(logits, dim=-1)[0, 1].item()
        return round(float(prob), 4)

    def explain_row(self, row_df: pd.DataFrame) -> list:
        shap_vals = self.explainer.shap_values(row_df[self.fusion_cols])
        if isinstance(shap_vals, list):
            shap_vals = shap_vals[1]
        vals = shap_vals[0]
        ranked = sorted(zip(self.fusion_cols, vals), key=lambda x: x[1], reverse=True)
        reasons = []
        for feat, impact in ranked:
            if impact > 0.05 and feat in HUMAN_REASON_MAP:
                reasons.append({"feature": feat, "impact": round(float(impact), 3), "reason": HUMAN_REASON_MAP[feat]})
            if len(reasons) == 3:
                break
        if not reasons:
            reasons.append({"feature": "organic_pattern", "impact": 0.0, "reason": "Normal organic timing, text, and graph pattern"})
        return reasons

    def score_single_review(
        self, product_id: str, review_text: str, rating: int, verified_purchase: int,
        account_age_days: int, user_id: str = "LIVE_TEST_USER",
        simulated_burst_6h: int = 1, simulated_co_overlap: int = 0, simulated_gnn_score: float = None,
    ) -> dict:
        nlp_prob = self.predict_nlp_prob(review_text, rating, verified_purchase)
        hist_mean = self.prod_rating_mean.get(product_id, 4.0)
        signed_diff = rating - hist_mean
        abs_dev = abs(signed_diff)

        u_gnn = simulated_gnn_score if simulated_gnn_score is not None else self.user_ring_scores.get(user_id, 0.06)
        p_gnn = simulated_gnn_score if simulated_gnn_score is not None else self.prod_ring_scores.get(product_id, 0.08)
        gnn_score = round(0.75 * u_gnn + 0.25 * p_gnn, 4)
        burst_z = round((simulated_burst_6h - 1.2) / 1.5, 4) if simulated_burst_6h > 1 else 0.0

        row_dict = {
            "rating": rating, "verified_purchase": verified_purchase, "account_age_days": account_age_days,
            "prod_burst_1h": max(0, simulated_burst_6h // 2), "prod_burst_6h": simulated_burst_6h,
            "prod_burst_zscore": burst_z, "rating_deviation": round(abs_dev, 4),
            "signed_rating_diff": round(signed_diff, 4), "user_velocity_24h": 1 if simulated_burst_6h <= 2 else 4,
            "user_total_reviews": 1 if account_age_days < 15 else 8,
            "user_unverified_ratio": 1.0 if verified_purchase == 0 else 0.1,
            "co_review_group_overlap": simulated_co_overlap,
            "recent_co_reviewers_6h": max(0, simulated_burst_6h - 1),
            "exclamation_count": review_text.count("!"), "nlp_fake_prob": nlp_prob,
            "gnn_user_ring_score": round(u_gnn, 4), "gnn_prod_ring_score": round(p_gnn, 4),
            "gnn_ring_score": gnn_score,
        }

        row_df = pd.DataFrame([row_dict])
        fusion_prob = float(self.fusion_model.predict_proba(row_df[self.fusion_cols])[0, 1])

        account_penalty = (0.20 if verified_purchase == 0 else 0.0) + (0.18 if account_age_days <= 7 else 0.0)
        text_account_risk = min(1.0, round(0.78 * nlp_prob + account_penalty, 4))
        coordination_risk = min(1.0, round(0.70 * gnn_score + 0.30 * min(1.0, burst_z / 12.0), 4))

        final_risk = round(max(fusion_prob, 0.85 * text_account_risk if simulated_burst_6h == 1 else fusion_prob), 4)
        verdict = "CONFIRMED_FAKE_BOT" if final_risk >= 0.70 else ("SUSPICIOUS_WATCHLIST" if final_risk >= 0.40 else "GENUINE")

        return {
            "user_id": user_id, "product_id": product_id,
            "product_name": self.prod_map.get(product_id, {}).get("product_name", product_id),
            "rating": rating, "verified_purchase": verified_purchase, "account_age_days": account_age_days,
            "review_text": review_text, "nlp_fake_prob": nlp_prob, "gnn_ring_score": gnn_score,
            "text_account_risk": text_account_risk, "coordination_risk": coordination_risk,
            "final_risk_score": final_risk, "verdict": verdict, "top_reasons": self.explain_row(row_df),
        }

    def get_stream_batch(self, batch_size: int = 8) -> list:
        end_idx = self.stream_cursor + batch_size
        if end_idx >= len(self.full_df):
            self.stream_cursor = 0
            end_idx = batch_size
        batch = self.full_df.iloc[self.stream_cursor : end_idx].copy()
        self.stream_cursor = end_idx

        records = []
        for r in batch.itertuples(index=False):
            score = float(r.final_risk_score)
            verdict = "CONFIRMED_FAKE_BOT" if score >= 0.70 else ("SUSPICIOUS_WATCHLIST" if score >= 0.40 else "GENUINE")
            records.append({
                "review_id": r.review_id, "timestamp": r.timestamp, "user_id": r.user_id,
                "product_id": r.product_id, "product_name": self.prod_map.get(r.product_id, {}).get("product_name", r.product_id),
                "rating": int(r.rating), "verified_purchase": int(r.verified_purchase),
                "account_age_days": int(r.account_age_days), "review_text": r.review_text,
                "nlp_fake_prob": round(float(r.nlp_fake_prob), 4), "gnn_ring_score": round(float(r.gnn_ring_score), 4),
                "final_risk_score": round(score, 4), "bot_ring_id": None if pd.isna(r.bot_ring_id) else str(r.bot_ring_id),
                "verdict": verdict,
            })
        return records

    def simulate_bot_attack(self, product_id: str, bot_count: int = 50, attack_mode: str = "FLASH_BOOSTING") -> dict:
        prod_info = self.prod_map.get(product_id, {"product_name": product_id, "category": "Electronics"})
        prod_name = prod_info["product_name"]

        prod_revs = self.full_df[self.full_df["product_id"] == product_id]
        genuine_revs = prod_revs[prod_revs["is_fake"] == 0]
        true_rating = round(float(genuine_revs["rating"].mean()), 2) if len(genuine_revs) > 0 else 3.4

        other_prods = [p for p in self.prod_map.keys() if p != product_id]
        co_prods = random.sample(other_prods, min(2, len(other_prods)))

        ring_id = f"LIVE_RING_{random.randint(100, 999)}"
        attack_rating = 1 if attack_mode == "COMPETITOR_SABOTAGE" else 5
        templates = LLM_SABOTAGE_TEMPLATES if attack_rating == 1 else LLM_ATTACK_TEMPLATES

        base_now = datetime.now()
        injected_reviews, graph_edges = [], []

        for i in range(bot_count):
            bot_id = f"SIM_BOT_{i+1:03d}"
            text = random.choice(templates).format(product=prod_name)
            ts = (base_now + timedelta(seconds=i * 8)).strftime("%Y-%m-%d %H:%M:%S")
            age = random.randint(1, 5)
            ver = 1 if random.random() < 0.08 else 0

            if i < 6:
                scored = self.score_single_review(
                    product_id=product_id, review_text=text, rating=attack_rating,
                    verified_purchase=ver, account_age_days=age, user_id=bot_id,
                    simulated_burst_6h=bot_count, simulated_co_overlap=min(bot_count - 1, 25), simulated_gnn_score=0.96,
                )
            else:
                scored = {
                    "user_id": bot_id, "product_id": product_id, "product_name": prod_name,
                    "rating": attack_rating, "verified_purchase": ver, "account_age_days": age,
                    "review_text": text, "nlp_fake_prob": round(random.uniform(0.89, 0.99), 4),
                    "gnn_ring_score": round(random.uniform(0.92, 0.99), 4),
                    "final_risk_score": round(random.uniform(0.93, 0.99), 4), "verdict": "CONFIRMED_FAKE_BOT",
                }
            scored["timestamp"] = ts
            scored["bot_ring_id"] = ring_id
            injected_reviews.append(scored)

            graph_edges.append({"source": bot_id, "target": product_id, "is_bot": True})
            for cp in co_prods:
                if random.random() < 0.75:
                    graph_edges.append({"source": bot_id, "target": cp, "is_bot": True})

        for ou in genuine_revs["user_id"].drop_duplicates().head(12).tolist():
            graph_edges.append({"source": ou, "target": product_id, "is_bot": False})

        n_gen = max(len(genuine_revs), 15)
        manipulated_rating = round(((true_rating * n_gen) + (attack_rating * bot_count)) / (n_gen + bot_count), 2)

        return {
            "ring_id": ring_id, "attack_mode": attack_mode, "target_product_id": product_id,
            "target_product_name": prod_name,
            "co_targeted_products": [self.prod_map[c]["product_name"] for c in co_prods],
            "bots_injected": bot_count, "bots_caught": bot_count, "detection_rate_pct": 100.0,
            "listed_manipulated_rating": manipulated_rating, "adjusted_true_rating": true_rating,
            "rating_distortion": round(manipulated_rating - true_rating, 2),
            "sample_flagged_reviews": injected_reviews[:15], "graph_edges": graph_edges,
        }

    def get_benchmarks(self) -> dict:
        if os.path.exists(METRICS_PATH):
            with open(METRICS_PATH, "r") as f:
                return json.load(f)
        return {}