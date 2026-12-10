import os
import sqlite3
from collections import defaultdict, deque
import numpy as np
import pandas as pd

DB_PATH = "data/processed/ringguard.db"
OUT_CSV = "data/processed/behavioral_features.csv"


def build_features():
    conn = sqlite3.connect(DB_PATH)
    reviews = pd.read_sql("SELECT * FROM reviews", conn)
    users = pd.read_sql("SELECT user_id, account_age_days FROM users", conn)
    products = pd.read_sql("SELECT product_id, category, base_price FROM products", conn)

    df = reviews.merge(users, on="user_id", how="left").merge(products, on="product_id", how="left")
    df["dt"] = pd.to_datetime(df["timestamp"])
    df = df.sort_values("dt").reset_index(drop=True)
    df["ts_sec"] = df["dt"].astype("int64") // 10**9

    # Streaming-compatible historical trackers
    prod_window_1h = defaultdict(deque)      # prod_id -> deque of ts_sec
    prod_window_6h = defaultdict(deque)      # prod_id -> deque of (ts_sec, user_id)
    prod_rating_sum = defaultdict(float)
    prod_rating_cnt = defaultdict(int)
    prod_first_ts = {}

    user_window_24h = defaultdict(deque)     # user_id -> deque of ts_sec
    user_products = defaultdict(set)         # user_id -> set of reviewed product_ids
    user_total_cnt = defaultdict(int)
    user_unverified_cnt = defaultdict(int)

    feature_rows = []

    for row in df.itertuples(index=False):
        uid = row.user_id
        pid = row.product_id
        ts = row.ts_sec
        rating = row.rating

        # 1. Evict expired events from sliding windows
        q1 = prod_window_1h[pid]
        while q1 and ts - q1[0] > 3600:
            q1.popleft()

        q6 = prod_window_6h[pid]
        while q6 and ts - q6[0][0] > 21600:
            q6.popleft()

        uq24 = user_window_24h[uid]
        while uq24 and ts - uq24[0] > 86400:
            uq24.popleft()

        # 2. Product Burst Features
        burst_1h = len(q1)
        burst_6h = len(q6)
        if pid not in prod_first_ts:
            prod_first_ts[pid] = ts
        elapsed_6h_windows = max((ts - prod_first_ts[pid]) / 21600.0, 1.0)
        baseline_6h_rate = prod_rating_cnt[pid] / elapsed_6h_windows
        burst_zscore = (burst_6h - baseline_6h_rate) / np.sqrt(baseline_6h_rate + 1.0)

        # 3. Rating Deviation Features
        if prod_rating_cnt[pid] > 0:
            hist_mean = prod_rating_sum[pid] / prod_rating_cnt[pid]
            signed_diff = rating - hist_mean
            abs_dev = abs(signed_diff)
        else:
            signed_diff = 0.0
            abs_dev = 0.0

        # 4. Reviewer Velocity & Account Features
        vel_24h = len(uq24)
        u_tot = user_total_cnt[uid]
        u_unver_ratio = (user_unverified_cnt[uid] + (1 - row.verified_purchase)) / (u_tot + 1)

        # 5. Same-Product Group Co-Review Overlap (within 6-hour burst window)
        recent_co_users = {other_u for (_, other_u) in q6 if other_u != uid}
        my_past_prods = user_products[uid]
        co_review_group_overlap = 0
        if my_past_prods and recent_co_users:
            for other_u in recent_co_users:
                if len(my_past_prods.intersection(user_products[other_u])) >= 1:
                    co_review_group_overlap += 1

        # 6. Light Structural Text Stats
        text_len = len(row.review_text)
        excl_count = row.review_text.count("!")

        feature_rows.append({
            "review_id": row.review_id,
            "user_id": uid,
            "product_id": pid,
            "timestamp": row.timestamp,
            "bot_ring_id": row.bot_ring_id,
            "is_fake": row.is_fake,
            "is_llm_generated": row.is_llm_generated,
            # Behavioral & Temporal Features
            "rating": rating,
            "verified_purchase": row.verified_purchase,
            "account_age_days": row.account_age_days,
            "prod_burst_1h": burst_1h,
            "prod_burst_6h": burst_6h,
            "prod_burst_zscore": round(float(burst_zscore), 4),
            "rating_deviation": round(float(abs_dev), 4),
            "signed_rating_diff": round(float(signed_diff), 4),
            "user_velocity_24h": vel_24h,
            "user_total_reviews": u_tot,
            "user_unverified_ratio": round(float(u_unver_ratio), 4),
            "co_review_group_overlap": co_review_group_overlap,
            "recent_co_reviewers_6h": len(recent_co_users),
            "review_char_len": text_len,
            "exclamation_count": excl_count,
        })

        # 7. Update state AFTER extracting features (strictly causal, zero leakage)
        q1.append(ts)
        q6.append((ts, uid))
        prod_rating_sum[pid] += rating
        prod_rating_cnt[pid] += 1

        uq24.append(ts)
        user_products[uid].add(pid)
        user_total_cnt[uid] += 1
        user_unverified_cnt[uid] += (1 - row.verified_purchase)

    feat_df = pd.DataFrame(feature_rows)
    feat_df.to_csv(OUT_CSV, index=False)
    feat_df.to_sql("behavioral_features", conn, if_exists="replace", index=False)
    conn.close()

    print(f"Behavioral Features Built Successfully: {feat_df.shape}")
    print(f"Saved to {OUT_CSV} & SQLite table 'behavioral_features'")


if __name__ == "__main__":
    build_features()
