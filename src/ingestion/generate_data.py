import os
import random
import sqlite3
from datetime import datetime, timedelta
import numpy as np
import pandas as pd

SEED = 42
random.seed(SEED)
np.random.seed(SEED)

DB_PATH = "data/processed/ringguard.db"
CSV_PATH = "data/processed/reviews_dataset.csv"

CATEGORIES = ["Electronics", "Home & Kitchen", "Beauty & Personal Care", "Fashion", "Fitness"]

PRODUCT_NAMES = [
    "AeroSound Wireless Earbuds", "ProChef Stainless Blender", "HydraGlow Vitamin C Serum",
    "UrbanStride Running Shoes", "ZenFit Smart Fitness Band", "UltraClear 4K Webcam",
    "BrewMaster Espresso Maker", "PureSilk Night Repair Cream", "FlexiDesk Laptop Stand",
    "PowerCore 20000mAh Powerbank", "ChefKnife Ceramic Set", "DermaShield Sunscreen SPF50",
    "ArcticChill Insulated Flask", "SoundWave Bluetooth Speaker", "ErgoGrip Gaming Mouse",
    "VelvetMatte Lip Tint", "LumiDesk LED Study Lamp", "EcoClean Robot Vacuum",
    "StrideMax Gym Backpack", "CloudComfort Memory Pillow"
]

ORGANIC_POSITIVE = [
    "Battery backup easily lasts 2 days with normal usage. Mic quality could be slightly better outdoors though.",
    "Bought this during sale. Build quality is solid for the price and delivery was quick.",
    "Using it for three weeks now. Works smoothly, no heating issues so far.",
    "Good value for money. Packaging was neat and setup took less than five minutes.",
    "I have been testing this daily at my office desk for over a month now. The grip feels sturdy, charging speed matches what was advertised, and it hasn't shown any wear yet. Definitely satisfied with how reliable it has been.",
    "Ordered this after comparing three different brands. While the box looked slightly dented on arrival, the actual unit works without any glitches. Sound clarity and battery standby are both quite practical for everyday commuting.",
    "Color is slightly darker than the photo, but performance is great for regular family use.",
    "Replaced my old model with this one last week. Noticeable upgrade in speed, ergonomics, and overall finish compared to what I used earlier."
]

ORGANIC_NEUTRAL = [
    "Average product. Does the basic job fine, nothing extraordinary.",
    "Decent quality, though the instructions manual is very confusing and took time to figure out.",
    "Works okay for light weekend use, wouldn't recommend if you need heavy daily performance.",
    "Price feels slightly high for the features offered, otherwise build quality is acceptable."
]

ORGANIC_NEGATIVE = [
    "Stopped working properly after ten days. Customer support took forever to reply to my ticket.",
    "Material feels cheap and flimsy. Not worth the money I paid.",
    "Received a slightly scratched piece and the battery drains way too fast even on standby mode.",
    "Disappointed with the real-world performance. Initiated a return request this morning."
]

LLM_POSITIVE_TEMPLATES = [
    "This {product} has completely exceeded my expectations in every possible way. The craftsmanship, performance, and attention to detail are truly unmatched. A genuine game changer for my daily routine—highly recommend!",
    "I am thoroughly impressed by the exceptional quality of this {product}. From the sleek design to its seamless functionality, everything works effortlessly right out of the box. Worth every penny!",
    "Hands down the best {product} currently on the market. Remarkable build quality and consistent top-tier results every single time. Do not hesitate to purchase!",
    "An absolute must-have {product}! Blends durability, efficiency, and modern aesthetics seamlessly. Truly an extraordinary purchase.",
    "Five stars! Exceptional reliability, unmatched value, and flawless performance. Transformed my everyday experience completely."
]

LLM_SABOTAGE_TEMPLATES = [
    "Worst {product} I have ever encountered. Completely defective out of the box, terrible build quality, and a total waste of money. Stay far away!",
    "Extremely disappointed with this {product}. Poorly manufactured and failed immediately. Save your hard-earned money and look elsewhere.",
    "Terrible experience with this {product}. Unreliable quality, awful performance, and zero durability. Deserves one star."
]

def init_database(db_path: str) -> sqlite3.Connection:
    os.makedirs(os.path.dirname(db_path), exist_ok=True)
    if os.path.exists(db_path):
        os.remove(db_path)
    conn = sqlite3.connect(db_path)
    conn.executescript("""
    CREATE TABLE users (user_id TEXT PRIMARY KEY, account_age_days INTEGER, is_bot INTEGER, bot_ring_id TEXT);
    CREATE TABLE products (product_id TEXT PRIMARY KEY, product_name TEXT, category TEXT, base_price REAL);
    CREATE TABLE bot_rings (ring_id TEXT PRIMARY KEY, attack_type TEXT, ring_size INTEGER, target_product_id TEXT, attack_start_time TEXT);
    CREATE TABLE reviews (
        review_id TEXT PRIMARY KEY, user_id TEXT, product_id TEXT, rating INTEGER,
        review_text TEXT, timestamp TEXT, verified_purchase INTEGER,
        is_fake INTEGER, is_llm_generated INTEGER, bot_ring_id TEXT
    );
    CREATE INDEX idx_reviews_product ON reviews(product_id);
    CREATE INDEX idx_reviews_user ON reviews(user_id);
    CREATE INDEX idx_reviews_timestamp ON reviews(timestamp);
    """)
    conn.commit()
    return conn

def generate_dataset():
    conn = init_database(DB_PATH)
    base_time = datetime(2026, 9, 1, 8, 0, 0)

    products = [
        {"product_id": f"PROD_{i:04d}", "product_name": f"{random.choice(PRODUCT_NAMES)} Gen-{i % 5 + 1}",
         "category": random.choice(CATEGORIES), "base_price": round(random.uniform(299, 14999), 2)}
        for i in range(150)
    ]
    pd.DataFrame(products).to_sql("products", conn, if_exists="append", index=False)

    users = [
        {"user_id": f"USER_{i:05d}", "account_age_days": random.randint(5, 1200), "is_bot": 0, "bot_ring_id": None}
        for i in range(4000)
    ]

    reviews = []
    rev_counter = 1
    for _ in range(15000):
        user = random.choice(users)
        prod = random.choice(products)
        rating = int(np.random.choice([1, 2, 3, 4, 5], p=[0.08, 0.07, 0.15, 0.32, 0.38]))
        text = random.choice(ORGANIC_POSITIVE if rating >= 4 else (ORGANIC_NEUTRAL if rating == 3 else ORGANIC_NEGATIVE))
        ts = base_time + timedelta(days=random.randint(0, 89), hours=random.randint(0, 23), minutes=random.randint(0, 59))
        reviews.append({
            "review_id": f"REV_{rev_counter:06d}", "user_id": user["user_id"], "product_id": prod["product_id"],
            "rating": rating, "review_text": text, "timestamp": ts.strftime("%Y-%m-%d %H:%M:%S"),
            "verified_purchase": 1 if random.random() < 0.80 else 0,
            "is_fake": 0, "is_llm_generated": 0, "bot_ring_id": None
        })
        rev_counter += 1

    # Add 3 genuine Flash-Sale organic bursts (hard negatives so burst alone isn't trivial)
    for sale_prod in random.sample(products, 3):
        sale_ts = base_time + timedelta(days=random.randint(10, 75), hours=12)
        for u in random.sample(users, 30):
            reviews.append({
                "review_id": f"REV_{rev_counter:06d}", "user_id": u["user_id"], "product_id": sale_prod["product_id"],
                "rating": random.choice([4, 5]), "review_text": random.choice(ORGANIC_POSITIVE),
                "timestamp": (sale_ts + timedelta(minutes=random.randint(0, 240))).strftime("%Y-%m-%d %H:%M:%S"),
                "verified_purchase": 1, "is_fake": 0, "is_llm_generated": 0, "bot_ring_id": None
            })
            rev_counter += 1

    bot_rings = []
    target_products = random.sample(products, 15)
    for r_idx, target_prod in enumerate(target_products):
        ring_id = f"RING_{r_idx:03d}"
        attack_type = "FLASH_BOOSTING" if r_idx < 6 else ("SLEEPER_CAMOUFLAGE" if r_idx < 11 else "COMPETITOR_SABOTAGE")
        ring_size = random.randint(25, 45)
        attack_start = base_time + timedelta(days=random.randint(15, 85), hours=random.randint(10, 18))
        bot_rings.append({
            "ring_id": ring_id, "attack_type": attack_type, "ring_size": ring_size,
            "target_product_id": target_prod["product_id"], "attack_start_time": attack_start.strftime("%Y-%m-%d %H:%M:%S")
        })

        ring_bots = []
        for b in range(ring_size):
            age = random.randint(45, 220) if attack_type == "SLEEPER_CAMOUFLAGE" else random.randint(1, 25)
            bot_user = {"user_id": f"BOT_{r_idx:02d}_{b:03d}", "account_age_days": age, "is_bot": 1, "bot_ring_id": ring_id}
            users.append(bot_user)
            ring_bots.append(bot_user)

        co_products = random.sample([p for p in products if p["product_id"] != target_prod["product_id"]], 3)
        for bot in ring_bots:
            if attack_type == "SLEEPER_CAMOUFLAGE":
                for cam_prod in random.sample(products, 2):
                    cam_ts = attack_start - timedelta(days=random.randint(10, 30))
                    reviews.append({
                        "review_id": f"REV_{rev_counter:06d}", "user_id": bot["user_id"], "product_id": cam_prod["product_id"],
                        "rating": random.choice([4, 5]), "review_text": random.choice(ORGANIC_POSITIVE),
                        "timestamp": cam_ts.strftime("%Y-%m-%d %H:%M:%S"),
                        "verified_purchase": 1, "is_fake": 0, "is_llm_generated": 0, "bot_ring_id": ring_id
                    })
                    rev_counter += 1

            for prod in [target_prod] + random.sample(co_products, 2):
                burst_ts = attack_start + timedelta(minutes=random.randint(0, 180))
                rating = 1 if attack_type == "COMPETITOR_SABOTAGE" else 5
                tpl = random.choice(LLM_SABOTAGE_TEMPLATES if rating == 1 else LLM_POSITIVE_TEMPLATES)
                reviews.append({
                    "review_id": f"REV_{rev_counter:06d}", "user_id": bot["user_id"], "product_id": prod["product_id"],
                    "rating": rating, "review_text": tpl.format(product=prod["product_name"]),
                    "timestamp": burst_ts.strftime("%Y-%m-%d %H:%M:%S"),
                    "verified_purchase": 1 if random.random() < 0.25 else 0,
                    "is_fake": 1, "is_llm_generated": 1, "bot_ring_id": ring_id
                })
                rev_counter += 1

    reviews_df = pd.DataFrame(reviews).sort_values("timestamp").reset_index(drop=True)
    pd.DataFrame(users).to_sql("users", conn, if_exists="append", index=False)
    pd.DataFrame(bot_rings).to_sql("bot_rings", conn, if_exists="append", index=False)
    reviews_df.to_sql("reviews", conn, if_exists="append", index=False)
    reviews_df.to_csv(CSV_PATH, index=False)
    conn.close()
    print(f"Updated Realistic Dataset: {len(reviews_df):,} reviews | Fakes: {(reviews_df['is_fake']==1).sum():,}")

if __name__ == "__main__":
    generate_dataset()
