import gc
import json
import os
import numpy as np
import pandas as pd
import torch
from sklearn.metrics import average_precision_score, f1_score, precision_score, recall_score, roc_auc_score
from torch.utils.data import DataLoader, Dataset
from transformers import AutoModelForSequenceClassification, AutoTokenizer

REVIEWS_CSV = "data/processed/reviews_dataset.csv"
OUT_NLP_CSV = "data/processed/nlp_features.csv"
SAVE_DIR = "models_artifacts/distilbert_llm_detector"
METRICS_PATH = "models_artifacts/benchmark_results.json"
MODEL_NAME = "distilbert-base-uncased"


class ReviewDataset(Dataset):
    def __init__(self, texts, labels, tokenizer, max_len=96):
        self.encodings = tokenizer(
            list(texts), truncation=True, padding="max_length", max_length=max_len, return_tensors="pt"
        )
        self.labels = torch.tensor(list(labels), dtype=torch.long)

    def __len__(self):
        return len(self.labels)

    def __getitem__(self, idx):
        return {
            "input_ids": self.encodings["input_ids"][idx],
            "attention_mask": self.encodings["attention_mask"][idx],
            "labels": self.labels[idx],
        }


def predict_probs(model, texts, tokenizer, device, batch_size=64):
    model.eval()
    all_probs = []
    with torch.no_grad():
        for i in range(0, len(texts), batch_size):
            batch_texts = list(texts[i : i + batch_size])
            enc = tokenizer(
                batch_texts, truncation=True, padding=True, max_length=96, return_tensors="pt"
            ).to(device)
            logits = model(**enc).logits
            probs = torch.softmax(logits, dim=-1)[:, 1].cpu().numpy()
            all_probs.extend(probs)
    return np.array(all_probs)


def train_distilbert():
    os.makedirs(SAVE_DIR, exist_ok=True)
    device = torch.device("mps" if torch.backends.mps.is_available() else "cpu")
    print(f"Training DistilBERT on device: {device}")

    df = pd.read_csv(REVIEWS_CSV)

    # Combine rating + verified tag + review text so DistilBERT also spots rating-text mismatch
    df["model_input"] = (
        "Rating: " + df["rating"].astype(str) + " stars | Verified: "
        + df["verified_purchase"].map({1: "Yes", 0: "No"}) + " | Review: " + df["review_text"]
    )

    # Exact same ring-aware & time-aware split as LightGBM Baseline
    test_rings = {"RING_011", "RING_012", "RING_013", "RING_014"}
    is_test_ring = df["bot_ring_id"].isin(test_rings)
    organic_idx = df[df["bot_ring_id"].isna()].index
    test_organic_idx = set(organic_idx[int(len(organic_idx) * 0.75) :])

    test_mask = is_test_ring | df.index.isin(test_organic_idx)
    train_df = df[~test_mask].reset_index(drop=True)
    test_df = df[test_mask].reset_index(drop=True)

    # Balanced subset for fast, cool M1 training (~4,200 rows)
    pos_train = train_df[train_df["is_fake"] == 1]
    neg_train = train_df[train_df["is_fake"] == 0].sample(n=min(3000, (train_df["is_fake"] == 0).sum()), random_state=42)
    balanced_train = pd.concat([pos_train, neg_train]).sample(frac=1.0, random_state=42).reset_index(drop=True)

    tokenizer = AutoTokenizer.from_pretrained(MODEL_NAME)
    model = AutoModelForSequenceClassification.from_pretrained(MODEL_NAME, num_labels=2).to(device)

    train_ds = ReviewDataset(balanced_train["model_input"], balanced_train["is_fake"], tokenizer)
    train_loader = DataLoader(train_ds, batch_size=16, shuffle=True)

    optimizer = torch.optim.AdamW(model.parameters(), lr=3e-5, weight_decay=0.01)

    for epoch in range(2):
        model.train()
        total_loss = 0.0
        for step, batch in enumerate(train_loader, 1):
            optimizer.zero_grad()
            input_ids = batch["input_ids"].to(device)
            attention_mask = batch["attention_mask"].to(device)
            labels = batch["labels"].to(device)

            outputs = model(input_ids=input_ids, attention_mask=attention_mask, labels=labels)
            loss = outputs.loss
            loss.backward()
            optimizer.step()
            total_loss += loss.item()

            if step % 80 == 0 or step == len(train_loader):
                print(f"  Epoch {epoch+1}/2 | Step {step}/{len(train_loader)} | Loss: {total_loss/step:.4f}")

    # Evaluate on unseen test split
    test_probs = predict_probs(model, test_df["model_input"], tokenizer, device)
    test_preds = (test_probs >= 0.5).astype(int)
    y_test = test_df["is_fake"].values

    metrics = {
        "PR_AUC": round(float(average_precision_score(y_test, test_probs)), 4),
        "ROC_AUC": round(float(roc_auc_score(y_test, test_probs)), 4),
        "F1_Score": round(float(f1_score(y_test, test_preds)), 4),
        "Precision": round(float(precision_score(y_test, test_preds)), 4),
        "Recall": round(float(recall_score(y_test, test_preds)), 4),
    }

    print("\n=== Model 2: DistilBERT LLM & Text Detector (Unseen Test) ===")
    for k, v in metrics.items():
        print(f"  {k:<10}: {v}")

    # Score all reviews for downstream Meta-Fusion & save model
    print("\nScoring all reviews & saving DistilBERT artifacts...")
    df["nlp_fake_prob"] = np.round(predict_probs(model, df["model_input"], tokenizer, device), 4)
    df[["review_id", "nlp_fake_prob"]].to_csv(OUT_NLP_CSV, index=False)

    model.cpu()
    model.save_pretrained(SAVE_DIR)
    tokenizer.save_pretrained(SAVE_DIR)

    if os.path.exists(METRICS_PATH):
        with open(METRICS_PATH, "r") as f:
            results = json.load(f)
    else:
        results = {}
    results["Model_2_DistilBERT_Text"] = metrics
    with open(METRICS_PATH, "w") as f:
        json.dump(results, f, indent=2)

    gc.collect()
    if torch.backends.mps.is_available():
        torch.mps.empty_cache()
    print(f"Saved DistilBERT model to {SAVE_DIR} & NLP scores to {OUT_NLP_CSV}")


if __name__ == "__main__":
    train_distilbert()
