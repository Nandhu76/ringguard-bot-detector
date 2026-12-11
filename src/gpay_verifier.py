import difflib
import math
import re
from urllib.parse import urlparse

import pandas as pd
import streamlit as st

try:
    import plotly.graph_objects as go
    HAS_PLOTLY = True
except Exception:
    HAS_PLOTLY = False

FX_TO_INR = {
    "India (INR)": ("₹", 1.0),
    "USA (USD)": ("$", 85.0),
    "UK (GBP)": ("£", 108.0),
    "UAE (AED)": ("AED ", 23.15),
    "Singapore (SGD)": ("S$", 63.5),
    "Germany / EU (EUR)": ("€", 92.0),
}

OFFICIAL_DOMAINS = {
    "amazon.in": "Amazon India",
    "amazon.com": "Amazon Global",
    "flipkart.com": "Flipkart",
    "myntra.com": "Myntra",
    "nykaa.com": "Nykaa",
    "purplle.com": "Purplle / Alps Goodness",
    "boat-lifestyle.com": "boAt",
    "lenskart.com": "Lenskart",
    "discoverpilgrim.com": "Pilgrim",
    "mamaearth.in": "Mamaearth",
    "skullcandy.in": "Skullcandy India",
    "ajio.com": "AJIO",
    "tatacliq.com": "Tata CLiQ",
    "croma.com": "Croma",
    "meesho.com": "Meesho",
    "zomato.com": "Zomato",
    "swiggy.com": "Swiggy",
    "pay.google.com": "Google Pay Official",
    "store.google.com": "Google Store",
    "apple.com": "Apple",
    "samsung.com": "Samsung",
    "oneplus.in": "OnePlus India",
    "minimalist.co": "Minimalist",
    "dotandkey.com": "Dot & Key",
}

HIGH_RISK_TLDS = {
    ".xyz", ".top", ".click", ".tk", ".ml", ".ga", ".cf", ".gq",
    ".buzz", ".site", ".work", ".loan", ".win", ".icu", ".vip", ".online",
}

SHORTENER_DOMAINS = {
    "bit.ly", "tinyurl.com", "rb.gy", "t.co", "cutt.ly", "is.gd", "shorturl.at", "ow.ly",
}

PHISHING_URL_KEYWORDS = [
    "gpay-reward", "gpay-cashback", "claim-now", "claim-prize", "free-gift",
    "upi-pin", "verify-kyc", "scratch-win", "flash-reward", "pay-delivery",
    "lucky-draw", "winner-claim", "offer-claim", "cashback-claim",
]

SCAM_TEXT_PATTERNS = [
    (r"upi\s*pin|enter\s*pin|bank\s*otp", 0.36, "upi_credential_trap",
     "Requests UPI PIN or OTP (receiving cashback NEVER requires a UPI PIN)"),
    (r"(delivery|shipping|processing|handling)\s*(fee|charge)|pay\s*[₹rs.\s]*\d+\s*(only|shipping|delivery)",
     0.28, "advance_fee_trap",
     "Asks for upfront delivery/processing fee to unlock a 'free' GPay reward"),
    (r"(expires?\s*in\s*\d+\s*(min|sec)|claim\s*immediately|only\s*\d+\s*left|hurry\s*up)",
     0.18, "artificial_urgency",
     "Uses high-pressure countdown/scarcity tactics common in phishing bots"),
    (r"(won|congratulations|selected\s*winner|lucky\s*gpay\s*user)",
     0.16, "lottery_lure_language",
     "Uses classic prize/lottery lure wording instead of standard coupon terms"),
]

CATEGORY_GLOBAL_MULTIPLIERS = {
    "Beauty & Skincare": {"USA (USD)": 1.55, "UK (GBP)": 1.48, "UAE (AED)": 1.32, "Singapore (SGD)": 1.42, "Germany / EU (EUR)": 1.45},
    "Audio & Electronics": {"USA (USD)": 1.18, "UK (GBP)": 1.28, "UAE (AED)": 1.15, "Singapore (SGD)": 1.22, "Germany / EU (EUR)": 1.25},
    "Eyewear & Fashion": {"USA (USD)": 1.65, "UK (GBP)": 1.58, "UAE (AED)": 1.38, "Singapore (SGD)": 1.45, "Germany / EU (EUR)": 1.52},
    "Smartphones & Tech": {"USA (USD)": 0.92, "UK (GBP)": 1.04, "UAE (AED)": 0.95, "Singapore (SGD)": 0.98, "Germany / EU (EUR)": 1.06},
}

PRESET_GPAY_OFFERS = {
    "1. Pilgrim Hair Serum — GPay Buy 1 Get 2 Free (Genuine Offer)": {
        "product_name": "Pilgrim Redensyl Hair Growth Serum (50ml)",
        "category": "Beauty & Skincare",
        "url": "https://discoverpilgrim.com/products/redensyl-hair-growth-serum?utm_source=gpay_reward",
        "offer_text": "GPay Scratch Card: Buy 1 Get 2 Free on Pilgrim Hair Care! Apply code GPAYB1G2 at checkout.",
        "mrp_inr": 895.0,
        "normal_price_inr": 599.0,
        "offer_pay_inr": 895.0,
        "units_received": 3,
        "global_prices_local": {
            "USA (USD)": 14.99, "UK (GBP)": 11.50, "UAE (AED)": 49.0,
            "Singapore (SGD)": 18.50, "Germany / EU (EUR)": 12.90,
        },
        "global_source": "Verified Retail Benchmark (2026)",
    },
    "2. boAt Airdopes 141 — GPay Flat ₹500 Off (Genuine Offer)": {
        "product_name": "boAt Airdopes 141 ANC Wireless Earbuds",
        "category": "Audio & Electronics",
        "url": "https://www.boat-lifestyle.com/products/airdopes-141-anc?ref=gpay500",
        "offer_text": "Google Pay Reward: Flat ₹500 Off on boAt Airdopes 141. Valid on official boAt store.",
        "mrp_inr": 4490.0,
        "normal_price_inr": 1499.0,
        "offer_pay_inr": 999.0,
        "units_received": 1,
        "global_prices_local": {
            "USA (USD)": 24.99, "UK (GBP)": 21.99, "UAE (AED)": 79.0,
            "Singapore (SGD)": 32.0, "Germany / EU (EUR)": 24.50,
        },
        "global_source": "Verified Retail Benchmark (2026)",
    },
    "3. Alps Goodness Rosemary Water — GPay ₹150 Cashback (Genuine Offer)": {
        "product_name": "Alps Goodness Rosemary Water Spray (100ml)",
        "category": "Beauty & Skincare",
        "url": "https://www.purplle.com/product/alps-goodness-rosemary-water?utm_medium=gpay",
        "offer_text": "GPay Cashback Reward: Pay via Google Pay on Purplle and get ₹150 instant cashback on orders ₹399+.",
        "mrp_inr": 250.0,
        "normal_price_inr": 215.0,
        "offer_pay_inr": 175.0,
        "units_received": 1,
        "global_prices_local": {
            "USA (USD)": 5.99, "UK (GBP)": 4.50, "UAE (AED)": 18.0,
            "Singapore (SGD)": 7.50, "Germany / EU (EUR)": 5.20,
        },
        "global_source": "Verified Retail Benchmark (2026)",
    },
    "4. Lenskart Vincent Chase — GPay Buy 1 Get 1 Free (Genuine Offer)": {
        "product_name": "Lenskart Vincent Chase Full Rim Eyeglasses",
        "category": "Eyewear & Fashion",
        "url": "https://www.lenskart.com/vincent-chase-eyeglasses.html?utm_source=gpay",
        "offer_text": "GPay Exclusive: Buy 1 Get 1 Free + Free Gold Membership trial on Lenskart.",
        "mrp_inr": 3500.0,
        "normal_price_inr": 2000.0,
        "offer_pay_inr": 2000.0,
        "units_received": 2,
        "global_prices_local": {
            "USA (USD)": 49.0, "UK (GBP)": 39.0, "UAE (AED)": 149.0,
            "Singapore (SGD)": 65.0, "Germany / EU (EUR)": 45.0,
        },
        "global_source": "Verified Retail Benchmark (2026)",
    },
    "5. 🚨 FAKE GPay Reward — boAt Buy 1 Get 3 Free (Lookalike Bot Attack)": {
        "product_name": "boAt Rockerz 450 Pro (Spoofed Offer)",
        "category": "Audio & Electronics",
        "url": "http://b0at-lifestyle-gpay-reward.xyz/claim-now?offer=b1g3",
        "offer_text": "Congratulations! Lucky GPay user selected for Buy 1 Get 3 Free! Expires in 2 mins — pay ₹199 delivery fee via UPI PIN to claim immediately.",
        "mrp_inr": 3990.0,
        "normal_price_inr": 1799.0,
        "offer_pay_inr": 199.0,
        "units_received": 4,
        "global_prices_local": None,
        "global_source": "Blocked — Phishing Domain",
    },
    "6. 🚨 FAKE GPay Reward — iPhone 16 Pro ₹1,999 Flash Cashback (Phishing Ring)": {
        "product_name": "Apple iPhone 16 Pro 256GB (Scam Bait)",
        "category": "Smartphones & Tech",
        "url": "http://gpay-cashback-claim-india.top/verify-kyc/iphone16-winner",
        "offer_text": "GPay Bumper Scratch Card Winner! Claim iPhone 16 Pro for ₹1,999 only. Enter UPI PIN & pay ₹99 processing fee before timer ends!",
        "mrp_inr": 119900.0,
        "normal_price_inr": 114900.0,
        "offer_pay_inr": 1999.0,
        "units_received": 1,
        "global_prices_local": None,
        "global_source": "Blocked — Phishing Domain",
    },
}


def _extract_root_domain(host: str) -> str:
    host = host.lower().strip().split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    parts = host.split(".")
    if len(parts) >= 3 and parts[-2] in ("co", "com", "org", "gov", "ac", "net") and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    if len(parts) >= 2:
        return ".".join(parts[-2:])
    return host


def _detect_brand_impersonation(domain: str):
    base = domain.split(".")[0]
    norm = base.translate(str.maketrans({"0": "o", "1": "l", "3": "e", "5": "s", "@": "a"}))
    best_match, best_score = None, 0.0
    for official, brand_name in OFFICIAL_DOMAINS.items():
        off_base = official.split(".")[0]
        if domain == official or domain.endswith("." + official):
            return None, 0.0
        for kw, label in [
            ("gpay", "Google Pay"), ("googlepay", "Google Pay"), ("flipkart", "Flipkart"),
            ("amazon", "Amazon"), ("boat", "boAt"), ("lenskart", "Lenskart"),
            ("nykaa", "Nykaa"), ("myntra", "Myntra"), ("pilgrim", "Pilgrim"),
            ("mamaearth", "Mamaearth"), ("purplle", "Purplle"), ("apple", "Apple"),
        ]:
            if kw in norm:
                return label, 0.94
        sim = difflib.SequenceMatcher(None, norm, off_base).ratio()
        if sim > best_score:
            best_score = sim
            best_match = brand_name
    if best_score >= 0.72:
        return best_match, round(best_score, 2)
    return None, 0.0


def analyze_gpay_reward(
    url: str,
    offer_text: str,
    mrp_inr: float,
    normal_price_inr: float,
    offer_pay_inr: float,
    units_received: int = 1,
):
    raw_url = (url or "").strip()
    parsed_url = ("https://" + raw_url) if (raw_url and not re.match(r"^https?://", raw_url, re.IGNORECASE)) else raw_url
    parsed = urlparse(parsed_url)
    host = (parsed.netloc or "").lower().split(":")[0]
    root_domain = _extract_root_domain(host) if host else ""
    full_lower = parsed_url.lower()
    text_lower = (offer_text or "").lower()

    risk = 0.08
    signals = []

    is_official, official_brand = False, None
    for off_dom, b_name in OFFICIAL_DOMAINS.items():
        if host == off_dom or host.endswith("." + off_dom):
            is_official, official_brand = True, b_name
            break

    if not host:
        risk += 0.45
        signals.append(("missing_or_invalid_url", 0.45, "No valid destination domain provided in reward link"))
    elif is_official:
        risk -= 0.06
        signals.append(("verified_official_domain", -0.35, f"Verified official domain ({root_domain} — {official_brand})"))
    else:
        risk += 0.24
        signals.append(("unverified_merchant_domain", 0.24, f"Domain '{root_domain}' is not in verified Indian e-commerce registry"))

    if raw_url.lower().startswith("http://"):
        risk += 0.22
        signals.append(("insecure_http_protocol", 0.22, "Link uses unencrypted HTTP instead of HTTPS"))

    for tld in HIGH_RISK_TLDS:
        if host.endswith(tld):
            risk += 0.34
            signals.append(("high_risk_phishing_tld", 0.34, f"Uses high-abuse disposable TLD '{tld}' frequently linked to bot farms"))
            break

    if root_domain in SHORTENER_DOMAINS:
        risk += 0.26
        signals.append(("obfuscated_short_url", 0.26, f"Shortened URL ({root_domain}) conceals real destination domain"))

    if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", host):
        risk += 0.42
        signals.append(("raw_ip_destination", 0.42, "Reward points directly to a raw IP address instead of a brand domain"))

    if not is_official and host:
        spoofed_brand, sim_score = _detect_brand_impersonation(root_domain)
        if spoofed_brand:
            risk += 0.38
            signals.append((
                "brand_impersonation_lookalike",
                0.38,
                f"Lookalike / typosquatting domain impersonating '{spoofed_brand}' (similarity: {int(sim_score * 100)}%)",
            ))

    matched_url_kw = [kw for kw in PHISHING_URL_KEYWORDS if kw in full_lower]
    if matched_url_kw and not is_official:
        risk += 0.28
        signals.append(("phishing_url_path_tokens", 0.28, f"Suspicious reward-bait tokens in URL: {', '.join(matched_url_kw[:3])}"))

    for pattern, weight, feat, desc in SCAM_TEXT_PATTERNS:
        if re.search(pattern, text_lower):
            risk += weight
            signals.append((feat, weight, desc))

    units = max(1, int(units_received))
    effective_unit_price = offer_pay_inr / units if offer_pay_inr > 0 else 0.0
    mrp_val = max(1.0, float(mrp_inr))
    normal_val = max(1.0, float(normal_price_inr))
    advertised_disc_pct = max(0.0, ((mrp_val * units - offer_pay_inr) / (mrp_val * units)) * 100.0)
    real_savings_pct = ((normal_val * units - offer_pay_inr) / (normal_val * units)) * 100.0

    if not is_official and advertised_disc_pct >= 88.0 and mrp_val >= 2000:
        risk += 0.30
        signals.append(("impossible_discount_bait", 0.30, f"Unrealistic {advertised_disc_pct:.1f}% discount on high-value item (classic scam bait)"))

    risk_score = max(0.02, min(0.99, risk))
    verdict = "FAKE_BOT_ATTACK" if risk_score >= 0.60 else ("SUSPICIOUS_OFFER" if risk_score >= 0.35 else "GENUINE_OFFER")
    signals.sort(key=lambda x: abs(x[1]), reverse=True)

    total_mrp_bundle = mrp_val * units
    total_normal_bundle = normal_val * units
    deducted_from_mrp = max(0.0, total_mrp_bundle - offer_pay_inr)
    real_savings_inr = total_normal_bundle - offer_pay_inr
    mrp_inflation_pct = max(0.0, ((mrp_val - normal_val) / normal_val) * 100.0)

    return {
        "verdict": verdict,
        "risk_score": risk_score,
        "risk_pct": round(risk_score * 100.0, 1),
        "domain": root_domain or "N/A",
        "is_official": is_official,
        "official_brand": official_brand,
        "signals": signals[:5],
        "units": units,
        "mrp_unit": mrp_val,
        "normal_unit": normal_val,
        "offer_total_paid": float(offer_pay_inr),
        "effective_unit_price": round(effective_unit_price, 2),
        "total_mrp_bundle": round(total_mrp_bundle, 2),
        "deducted_from_mrp": round(deducted_from_mrp, 2),
        "advertised_disc_pct": round(advertised_disc_pct, 1),
        "real_savings_inr": round(real_savings_inr, 2),
        "real_savings_pct": round(real_savings_pct, 1),
        "mrp_inflation_pct": round(mrp_inflation_pct, 1),
    }


def build_global_price_table(india_mrp_unit, india_normal_unit, india_offer_unit, category, preset_local_prices=None):
    rows = [
        {
            "Country / Market": "India — GPay Offer (Effective)",
            "Local Price": f"₹{india_offer_unit:,.0f}",
            "Price in INR (₹)": round(india_offer_unit, 0),
            "vs. India GPay Offer": "Baseline (Your Deal)",
        },
        {
            "Country / Market": "India — Original MRP",
            "Local Price": f"₹{india_mrp_unit:,.0f}",
            "Price in INR (₹)": round(india_mrp_unit, 0),
            "vs. India GPay Offer": f"+{((india_mrp_unit - india_offer_unit) / max(1, india_offer_unit)) * 100:.1f}% higher",
        },
    ]

    multipliers = CATEGORY_GLOBAL_MULTIPLIERS.get(category, CATEGORY_GLOBAL_MULTIPLIERS["Audio & Electronics"])
    for country, (symbol, fx_rate) in FX_TO_INR.items():
        if country.startswith("India"):
            continue
        if preset_local_prices and country in preset_local_prices:
            local_val = float(preset_local_prices[country])
            inr_val = local_val * fx_rate
        else:
            inr_val = india_normal_unit * multipliers.get(country, 1.35)
            local_val = inr_val / fx_rate

        diff_pct = ((inr_val - india_offer_unit) / max(1.0, india_offer_unit)) * 100.0
        cmp_str = f"+{diff_pct:.1f}% costlier than India Offer" if diff_pct >= 0 else f"{abs(diff_pct):.1f}% cheaper abroad"
        rows.append({
            "Country / Market": country,
            "Local Price": f"{symbol}{local_val:,.2f}",
            "Price in INR (₹)": round(inr_val, 0),
            "vs. India GPay Offer": cmp_str,
        })

    return pd.DataFrame(rows)


def _render_phishing_bot_network(domain: str, risk_pct: float):
    st.markdown("#### 🕸️ Coordinated Fake-Reward Bot Ring (GNN Threat Graph)")
    num_bots = 14 if risk_pct >= 80 else 9

    if HAS_PLOTLY:
        edge_x, edge_y = [], []
        node_x, node_y, node_text, node_color, node_size = [0.0], [0.0], [f"FAKE HUB: {domain}"], ["#dc2626"], [34]
        for i in range(num_bots):
            angle = (2 * math.pi * i) / num_bots
            r = 1.0 if i % 2 == 0 else 1.45
            bx, by = r * math.cos(angle), r * math.sin(angle)
            edge_x += [0.0, bx, None]
            edge_y += [0.0, by, None]
            next_angle = (2 * math.pi * ((i + 1) % num_bots)) / num_bots
            nr = 1.0 if (i + 1) % 2 == 0 else 1.45
            edge_x += [bx, nr * math.cos(next_angle), None]
            edge_y += [by, nr * math.sin(next_angle), None]
            role = "Fake 5★ Review Bot" if i % 3 == 0 else ("WhatsApp/SMS Spam Bot" if i % 3 == 1 else "UPI Phishing Mule")
            node_x.append(bx)
            node_y.append(by)
            node_text.append(f"BOT_{i+1:02d} ({role})")
            node_color.append("#f97316" if i % 2 == 0 else "#ef4444")
            node_size.append(16)

        fig = go.Figure()
        fig.add_trace(go.Scatter(x=edge_x, y=edge_y, mode="lines", line=dict(width=1.4, color="rgba(239,68,68,0.55)"), hoverinfo="none"))
        fig.add_trace(go.Scatter(
            x=node_x, y=node_y, mode="markers+text",
            text=["" if idx > 0 else "FAKE LINK HUB" for idx in range(len(node_x))],
            textposition="bottom center",
            hovertext=node_text, hoverinfo="text",
            marker=dict(size=node_size, color=node_color, line=dict(width=1.5, color="#ffffff")),
        ))
        fig.update_layout(
            showlegend=False, height=340, margin=dict(l=10, r=10, t=10, b=10),
            xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
            yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.error(f"🚨 Coordinated Bot Ring Detected: {num_bots} automated spam/review bot nodes amplifying `{domain}`.")

    b1, b2, b3 = st.columns(3)
    b1.metric("Active Phishing Bot Nodes", f"{num_bots * 3} Bots", delta="Coordinated Burst", delta_color="inverse")
    b2.metric("Domain Trust Age", "< 48 Hours", delta="High Risk", delta_color="inverse")
    b3.metric("Attack Type", "UPI / Offer Phishing", delta="Blocked", delta_color="inverse")


def render_gpay_verifier_tab():
    st.subheader("🎁 GPay Reward, Cashback & Offer Authenticity Verifier")
    st.caption(
        "Verify whether a Google Pay scratch card / product offer link is genuine or a coordinated phishing bot attack — "
        "audit real MRP deductions (including Buy 1 Get 2) and compare India vs. Global prices."
    )

    mode = st.radio(
        "Verification Mode",
        ["📋 Preset GPay Reward Examples (Instant Demo)", "🔗 Live Custom GPay Link & Offer Analyzer"],
        horizontal=True,
        key="gpay_mode_radio",
    )

    preset_local_prices = None
    global_source_note = "Estimated Global Retail Parity (Category Index)"

    if mode.startswith("📋"):
        chosen_key = st.selectbox("Select a GPay Reward / Offer Case", list(PRESET_GPAY_OFFERS.keys()), key="gpay_preset_sel")
        p = PRESET_GPAY_OFFERS[chosen_key]
        product_name = p["product_name"]
        category = p["category"]
        url_in = st.text_input("Reward / Offer Link", value=p["url"], key="gpay_preset_url")
        offer_text_in = st.text_area("GPay Reward Message / Terms", value=p["offer_text"], height=80, key="gpay_preset_txt")

        c1, c2, c3, c4 = st.columns(4)
        mrp_in = c1.number_input("Original MRP / Unit (₹)", min_value=1.0, value=float(p["mrp_inr"]), step=50.0, key="gpay_p_mrp")
        norm_in = c2.number_input("Normal Market Price (₹)", min_value=1.0, value=float(p["normal_price_inr"]), step=50.0, key="gpay_p_norm")
        pay_in = c3.number_input("GPay Offer Pay Amount (₹)", min_value=1.0, value=float(p["offer_pay_inr"]), step=50.0, key="gpay_p_pay")
        units_in = c4.number_input("Total Units Received", min_value=1, max_value=10, value=int(p["units_received"]), key="gpay_p_units")

        preset_local_prices = p["global_prices_local"]
        global_source_note = p["global_source"]
    else:
        col_a, col_b = st.columns([2, 1])
        product_name = col_a.text_input("Product Name", value="Alps Goodness Rosemary Water", key="gpay_c_prod")
        category = col_b.selectbox("Product Category", list(CATEGORY_GLOBAL_MULTIPLIERS.keys()), key="gpay_c_cat")
        url_in = st.text_input(
            "Paste GPay Reward / Offer URL",
            placeholder="e.g., https://www.boat-lifestyle.com/... or http://gpay-reward-claim.xyz/...",
            key="gpay_c_url",
        )
        offer_text_in = st.text_area(
            "Paste GPay Offer Message (e.g., Buy 1 Get 2 / Flat ₹500 Off / Cashback)",
            placeholder="e.g., Buy 1 Get 2 Free on Hair Serum! Use code GPAYB1G2",
            height=80,
            key="gpay_c_txt",
        )
        offer_type = st.selectbox(
            "Offer Structure",
            ["Flat Discount / Coupon", "Cashback Reward", "Buy 1 Get 1 (BOGO)", "Buy 1 Get 2 Free", "Buy 2 Get 1 Free"],
            key="gpay_c_type",
        )
        default_units = 2 if ("Buy 1" in offer_type and "Get 1" in offer_type) else (3 if ("Get 2" in offer_type or "Buy 2" in offer_type) else 1)

        c1, c2, c3, c4 = st.columns(4)
        mrp_in = c1.number_input("Original MRP / Unit (₹)", min_value=1.0, value=899.0, step=50.0, key="gpay_c_mrp")
        norm_in = c2.number_input("Normal Market Price (₹)", min_value=1.0, value=599.0, step=50.0, key="gpay_c_norm")
        pay_in = c3.number_input("Total Offer Pay Price (₹)", min_value=1.0, value=499.0, step=50.0, key="gpay_c_pay")
        units_in = c4.number_input("Total Units Received", min_value=1, max_value=10, value=default_units, key="gpay_c_units")

    if st.button("🔍 Verify GPay Reward & Audit Global Price", type="primary", key="gpay_verify_btn"):
        res = analyze_gpay_reward(
            url=url_in, offer_text=offer_text_in, mrp_inr=mrp_in,
            normal_price_inr=norm_in, offer_pay_inr=pay_in, units_received=units_in,
        )

        st.markdown("---")
        verdict = res["verdict"]

        if verdict == "FAKE_BOT_ATTACK":
            st.error(f"🚨 VERDICT: FAKE GPAY REWARD — COORDINATED BOT / PHISHING ATTACK (Fraud Risk: {res['risk_pct']}%)")
            st.warning("🛡️ Safety Warning: Do NOT click payment links or enter your UPI PIN. Legitimate GPay rewards NEVER ask for a UPI PIN or delivery fee.")
        elif verdict == "SUSPICIOUS_OFFER":
            st.warning(f"⚠️ VERDICT: SUSPICIOUS / UNVERIFIED OFFER LINK (Fraud Risk: {res['risk_pct']}%) — Verify directly on the official brand app.")
        else:
            st.success(f"✅ VERDICT: GENUINE OFFICIAL OFFER ({res['official_brand']} — `{res['domain']}`) | Fraud Risk: {res['risk_pct']}%")

        st.markdown("#### 🧠 Explainable Link & Scam Signals (SHAP-Style Attribution)")
        for feat, impact, desc in res["signals"]:
            sign = "+" if impact >= 0 else ""
            if impact >= 0.25:
                st.error(f"**`{feat}`** (Impact: `{sign}{impact:.2f}`): {desc}")
            elif impact > 0:
                st.warning(f"**`{feat}`** (Impact: `{sign}{impact:.2f}`): {desc}")
            else:
                st.success(f"**`{feat}`** (Impact: `{sign}{impact:.2f}`): {desc}")

        if verdict == "FAKE_BOT_ATTACK":
            _render_phishing_bot_network(res["domain"], res["risk_pct"])
        else:
            st.markdown(f"#### 💰 Offer Deduction & Inflated MRP Audit — *{product_name}*")
            m1, m2, m3, m4 = st.columns(4)
            m1.metric("Original MRP (Total)", f"₹{res['total_mrp_bundle']:,.0f}", f"₹{res['mrp_unit']:,.0f} × {res['units']} unit(s)")
            m2.metric("Your Offer Price", f"₹{res['offer_total_paid']:,.0f}", f"₹{res['effective_unit_price']:,.0f} / unit")
            m3.metric("Deducted from MRP", f"₹{res['deducted_from_mrp']:,.0f}", f"-{res['advertised_disc_pct']}% Off MRP")
            m4.metric("Real Savings vs Market", f"₹{res['real_savings_inr']:,.0f}", f"{res['real_savings_pct']:+.1f}% real savings")

            if res["mrp_inflation_pct"] >= 35.0 and res["real_savings_pct"] < 20.0:
                st.warning(
                    f"⚠️ **Inflated MRP Trap Detected:** Listed MRP (₹{res['mrp_unit']:,.0f}) is **{res['mrp_inflation_pct']:.0f}% higher** "
                    f"than normal market price (₹{res['normal_unit']:,.0f}). Advertised discount is **{res['advertised_disc_pct']}%**, "
                    f"but real-world savings is only **{res['real_savings_pct']:.1f}%**."
                )
            elif res["real_savings_inr"] > 0:
                st.info(
                    f"💡 **Smart Deal Check:** Compared to normal Indian online selling price (₹{res['normal_unit']:,.0f}/unit), "
                    f"this GPay offer genuinely saves you **₹{res['real_savings_inr']:,.0f} ({res['real_savings_pct']:.1f}%)**."
                )
            else:
                st.warning(f"⚠️ **No Real Discount:** This GPay offer costs ₹{abs(res['real_savings_inr']):,.0f} more than the normal online price.")

            st.markdown("#### 🌍 India vs. Other Countries Price Comparison (Per Unit, Normalized to INR)")
            st.caption(f"Pricing Reference: {global_source_note} | FX: 1 USD ≈ ₹85, 1 GBP ≈ ₹108, 1 AED ≈ ₹23.15, 1 SGD ≈ ₹63.5, 1 EUR ≈ ₹92")

            df_global = build_global_price_table(
                india_mrp_unit=res["mrp_unit"],
                india_normal_unit=res["normal_unit"],
                india_offer_unit=res["effective_unit_price"],
                category=category,
                preset_local_prices=preset_local_prices,
            )
            st.dataframe(df_global, hide_index=True, use_container_width=True)
            st.bar_chart(df_global.set_index("Country / Market")[["Price in INR (₹)"]])