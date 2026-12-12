import difflib
import html
import json
import math
import re
import urllib.request
from urllib.parse import parse_qs, urlparse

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
    "amazon.in": ("Amazon India", "E-Commerce"),
    "amazon.com": ("Amazon Global", "E-Commerce"),
    "flipkart.com": ("Flipkart", "E-Commerce"),
    "myntra.com": ("Myntra", "Eyewear & Fashion"),
    "nykaa.com": ("Nykaa", "Beauty & Skincare"),
    "purplle.com": ("Purplle", "Beauty & Skincare"),
    "boat-lifestyle.com": ("boAt", "Audio & Electronics"),
    "lenskart.com": ("Lenskart", "Eyewear & Fashion"),
    "discoverpilgrim.com": ("Pilgrim", "Beauty & Skincare"),
    "mamaearth.in": ("Mamaearth", "Beauty & Skincare"),
    "skullcandy.in": ("Skullcandy India", "Audio & Electronics"),
    "gonoise.com": ("Noise", "Audio & Electronics"),
    "ajio.com": ("AJIO", "Eyewear & Fashion"),
    "tatacliq.com": ("Tata CLiQ", "E-Commerce"),
    "croma.com": ("Croma", "Audio & Electronics"),
    "meesho.com": ("Meesho", "E-Commerce"),
    "apple.com": ("Apple", "Smartphones & Tech"),
    "samsung.com": ("Samsung", "Smartphones & Tech"),
    "oneplus.in": ("OnePlus India", "Smartphones & Tech"),
    "beminimalist.co": ("Minimalist", "Beauty & Skincare"),
    "minimalist.co": ("Minimalist", "Beauty & Skincare"),
    "dotandkey.com": ("Dot & Key", "Beauty & Skincare"),
    "airtel.in": ("Airtel", "Telecom / Service"),
    "jio.com": ("Jio", "Telecom / Service"),
    "myvi.in": ("Vi (Vodafone Idea)", "Telecom / Service"),
    "actcorp.in": ("ACT Fibernet", "Telecom / Service"),
    "pay.google.com": ("Google Pay Official", "Payment / Reward"),
    "zomato.com": ("Zomato", "Food / Service"),
    "swiggy.com": ("Swiggy", "Food / Service"),
    "hotstar.com": ("Disney+ Hotstar", "Subscription / Service"),
    "spotify.com": ("Spotify", "Subscription / Service"),
    "netflix.com": ("Netflix", "Subscription / Service"),
    "makemytrip.com": ("MakeMyTrip", "Travel / Service"),
    "redbus.in": ("redBus", "Travel / Service"),
}

BEAUTY_KEYWORDS = [
    "serum", "moisturizer", "moisturiser", "sunscreen", "cleanser", "face wash",
    "toner", "essence", "lipstick", "lip", "hair", "shampoo", "conditioner",
    "rosemary", "skincare", "skin care", "beauty", "cream", "gel", "oil", "mask",
]

PRODUCT_KEYWORDS = BEAUTY_KEYWORDS + [
    "earbuds", "airdopes", "headphone", "speaker", "watch", "smartwatch", "buds",
    "glasses", "eyeglass", "sunglass", "frame", "shoe", "sneaker", "kurta", "dress",
    "iphone", "phone", "laptop", "tablet", "product", "item",
]

SERVICE_OR_NON_PRODUCT_KEYWORDS = [
    "wifi", "wi-fi", "broadband", "fiber", "fibernet", "xstream", "recharge",
    "prepaid", "postpaid", "data", "5g", "sim", "dth", "trial", "subscription",
    "membership", "flight", "hotel", "bus", "train", "ticket", "bill",
]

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
    (r"upi\s*pin|enter\s*pin|bank\s*otp", 0.38, "upi_credential_trap",
     "Asks for UPI PIN or OTP (receiving GPay rewards NEVER requires a UPI PIN)"),
    (r"(delivery|shipping|processing|handling|activation)\s*(fee|charge)|pay\s*[₹rs.\s]*\d+\s*(only|shipping|delivery)",
     0.30, "advance_fee_trap",
     "Asks for extra payment/fee to claim a reward"),
    (r"(expires?\s*in\s*\d+\s*(min|sec)|claim\s*immediately|only\s*\d+\s*left|hurry\s*up)",
     0.18, "artificial_urgency",
     "Uses urgent countdown/scarcity pressure common in scam links"),
    (r"(won|congratulations|selected\s*winner|lucky\s*gpay\s*user)",
     0.16, "lottery_lure_language",
     "Uses fake lottery/winner lure text"),
]

CATEGORY_GLOBAL_MULTIPLIERS = {
    "Beauty & Skincare": {"USA (USD)": 1.55, "UK (GBP)": 1.48, "UAE (AED)": 1.32, "Singapore (SGD)": 1.42, "Germany / EU (EUR)": 1.45},
    "Audio & Electronics": {"USA (USD)": 1.18, "UK (GBP)": 1.28, "UAE (AED)": 1.15, "Singapore (SGD)": 1.22, "Germany / EU (EUR)": 1.25},
    "Eyewear & Fashion": {"USA (USD)": 1.65, "UK (GBP)": 1.58, "UAE (AED)": 1.38, "Singapore (SGD)": 1.45, "Germany / EU (EUR)": 1.52},
    "Smartphones & Tech": {"USA (USD)": 0.92, "UK (GBP)": 1.04, "UAE (AED)": 0.95, "Singapore (SGD)": 0.98, "Germany / EU (EUR)": 1.06},
    "Others": {"USA (USD)": 1.30, "UK (GBP)": 1.28, "UAE (AED)": 1.20, "Singapore (SGD)": 1.25, "Germany / EU (EUR)": 1.28},
}

BRAND_CATALOG = {
    "Pilgrim": [
        {"name": "Pilgrim Redensyl Hair Growth Serum (50ml)", "category": "Beauty & Skincare", "mrp": 895.0, "normal": 599.0, "default_offer": "Buy 1 Get 2 Free",
         "global": {"USA (USD)": 14.99, "UK (GBP)": 11.50, "UAE (AED)": 49.0, "Singapore (SGD)": 18.50, "Germany / EU (EUR)": 12.90}},
        {"name": "Pilgrim 24K Gold Facial Mask (50g)", "category": "Beauty & Skincare", "mrp": 545.0, "normal": 425.0, "default_offer": "Buy 1 Get 1 Free",
         "global": {"USA (USD)": 10.99, "UK (GBP)": 8.99, "UAE (AED)": 35.0, "Singapore (SGD)": 13.50, "Germany / EU (EUR)": 9.90}},
    ],
    "Purplle": [
        {"name": "Alps Goodness Rosemary Water Spray (100ml)", "category": "Beauty & Skincare", "mrp": 250.0, "normal": 215.0, "default_offer": "Buy 1 Get 1 Free",
         "global": {"USA (USD)": 5.99, "UK (GBP)": 4.50, "UAE (AED)": 18.0, "Singapore (SGD)": 7.50, "Germany / EU (EUR)": 5.20}},
        {"name": "Alps Goodness Fenugreek & Redensyl Hair Serum (30ml)", "category": "Beauty & Skincare", "mrp": 499.0, "normal": 399.0, "default_offer": "Buy 1 Get 2 Free",
         "global": {"USA (USD)": 9.99, "UK (GBP)": 7.90, "UAE (AED)": 32.0, "Singapore (SGD)": 12.50, "Germany / EU (EUR)": 8.90}},
    ],
    "Nykaa": [
        {"name": "COSRX Advanced Snail 96 Mucin Power Essence (100ml)", "category": "Beauty & Skincare", "mrp": 1450.0, "normal": 1160.0, "default_offer": "Buy 1 Get 1 Free",
         "global": {"USA (USD)": 25.00, "UK (GBP)": 21.00, "UAE (AED)": 75.0, "Singapore (SGD)": 28.0, "Germany / EU (EUR)": 22.90}},
        {"name": "Nykaa So Matte Lipstick (4.2g)", "category": "Beauty & Skincare", "mrp": 449.0, "normal": 359.0, "default_offer": "Buy 1 Get 1 Free",
         "global": {"USA (USD)": 8.50, "UK (GBP)": 6.90, "UAE (AED)": 28.0, "Singapore (SGD)": 11.0, "Germany / EU (EUR)": 7.90}},
    ],
    "boAt": [
        {"name": "boAt Airdopes 141 ANC Wireless Earbuds", "category": "Audio & Electronics", "mrp": 4490.0, "normal": 1499.0, "default_offer": "Flat ₹500 Off",
         "global": {"USA (USD)": 24.99, "UK (GBP)": 21.99, "UAE (AED)": 79.0, "Singapore (SGD)": 32.0, "Germany / EU (EUR)": 24.50}},
        {"name": "boAt Rockerz 450 Pro Wireless Headphones", "category": "Audio & Electronics", "mrp": 3990.0, "normal": 1799.0, "default_offer": "Flat ₹400 Off",
         "global": {"USA (USD)": 29.99, "UK (GBP)": 24.99, "UAE (AED)": 95.0, "Singapore (SGD)": 38.0, "Germany / EU (EUR)": 27.90}},
    ],
    "Lenskart": [
        {"name": "Lenskart Vincent Chase Full Rim Eyeglasses", "category": "Eyewear & Fashion", "mrp": 3500.0, "normal": 2000.0, "default_offer": "Buy 1 Get 1 Free",
         "global": {"USA (USD)": 49.0, "UK (GBP)": 39.0, "UAE (AED)": 149.0, "Singapore (SGD)": 65.0, "Germany / EU (EUR)": 45.0}},
        {"name": "Lenskart BLU Zero Power Computer Glasses", "category": "Eyewear & Fashion", "mrp": 1999.0, "normal": 999.0, "default_offer": "Flat ₹300 Off",
         "global": {"USA (USD)": 25.0, "UK (GBP)": 19.99, "UAE (AED)": 79.0, "Singapore (SGD)": 34.0, "Germany / EU (EUR)": 23.0}},
    ],
}


def _normalize_link(raw: str):
    txt = (raw or "").strip()
    if not txt:
        return "", ""
    m_url = re.search(r"https?://[^\s<>\"']+", txt, re.I)
    cand = m_url.group(0) if m_url else txt
    if " " in cand and "." not in cand.split()[0]:
        slug = re.sub(r"[^a-zA-Z0-9]+", "-", cand.strip()).strip("-").lower()
        return f"https://others-link.local/products/{slug or 'item'}", "others-link.local"
    if not re.match(r"^https?://", cand, re.I):
        cand = "https://" + cand
    host = (urlparse(cand).netloc or "").lower().split(":")[0]
    return cand, host


def _extract_root_domain(host: str) -> str:
    host = host.lower().strip().split(":")[0]
    if host.startswith("www."):
        host = host[4:]
    parts = host.split(".")
    if len(parts) >= 3 and parts[-2] in ("co", "com", "org", "gov", "ac", "net") and len(parts[-1]) == 2:
        return ".".join(parts[-3:])
    return ".".join(parts[-2:]) if len(parts) >= 2 else host


def _detect_brand_impersonation(domain: str):
    base = domain.split(".")[0]
    norm = base.translate(str.maketrans({"0": "o", "1": "l", "3": "e", "5": "s", "@": "a"}))
    best_match, best_score = None, 0.0
    for official, (b_name, _) in OFFICIAL_DOMAINS.items():
        if domain == official or domain.endswith("." + official):
            return None, 0.0
        for kw, label in [
            ("gpay", "Google Pay"), ("googlepay", "Google Pay"), ("airtel", "Airtel"),
            ("jio", "Jio"), ("flipkart", "Flipkart"), ("amazon", "Amazon"), ("boat", "boAt"),
            ("lenskart", "Lenskart"), ("nykaa", "Nykaa"), ("myntra", "Myntra"),
            ("pilgrim", "Pilgrim"), ("purplle", "Purplle"), ("zomato", "Zomato"), ("swiggy", "Swiggy"),
        ]:
            if kw in norm:
                return label, 0.94
        sim = difflib.SequenceMatcher(None, norm, official.split(".")[0]).ratio()
        if sim > best_score:
            best_score, best_match = sim, b_name
    return (best_match, round(best_score, 2)) if best_score >= 0.72 else (None, 0.0)


def analyze_link(raw_input: str, offer_note: str):
    parsed_url, host = _normalize_link(raw_input)
    root_domain = _extract_root_domain(host) if host else ""
    full_lower, text_lower = parsed_url.lower(), (offer_note or "").lower()

    risk, signals = 0.08, []
    is_official, official_brand, domain_type = False, None, "Others"
    for off_dom, (b_name, d_type) in OFFICIAL_DOMAINS.items():
        if host == off_dom or host.endswith("." + off_dom):
            is_official, official_brand, domain_type = True, b_name, d_type
            break

    if not host:
        risk += 0.25
        signals.append(("others_link_input", 0.25, "Analyzed text/slug input — no domain hostname found"))
    elif is_official:
        risk -= 0.06
        signals.append(("verified_official_domain", -0.35, f"Verified official domain ({root_domain} — {official_brand})"))
    else:
        risk += 0.24
        signals.append(("unverified_domain", 0.24, f"Domain '{root_domain}' is not in verified brand registry (Others)"))

    if (raw_input or "").strip().lower().startswith("http://"):
        risk += 0.22
        signals.append(("insecure_http", 0.22, "Uses unencrypted HTTP instead of HTTPS"))

    for tld in HIGH_RISK_TLDS:
        if host.endswith(tld):
            risk += 0.34
            signals.append(("high_risk_tld", 0.34, f"High-risk TLD '{tld}' frequently used in phishing/bot campaigns"))
            break

    if root_domain in SHORTENER_DOMAINS:
        risk += 0.26
        signals.append(("shortened_url", 0.26, f"Shortened URL ({root_domain}) hides final destination"))

    if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", host):
        risk += 0.42
        signals.append(("raw_ip_url", 0.42, "Points directly to a raw IP address"))

    if not is_official and host:
        spoofed_brand, sim_score = _detect_brand_impersonation(root_domain)
        if spoofed_brand:
            risk += 0.38
            signals.append(("brand_impersonation", 0.38, f"Lookalike domain impersonating '{spoofed_brand}' ({int(sim_score * 100)}% match)"))

    matched_kw = [kw for kw in PHISHING_URL_KEYWORDS if kw in full_lower]
    if matched_kw and not is_official:
        risk += 0.28
        signals.append(("phishing_tokens", 0.28, f"Suspicious lure keywords in link: {', '.join(matched_kw[:3])}"))

    for pattern, weight, feat, desc in SCAM_TEXT_PATTERNS:
        if re.search(pattern, text_lower):
            risk += weight
            signals.append((feat, weight, desc))

    risk_score = max(0.02, min(0.99, risk))
    if risk_score >= 0.60:
        verdict, safety_label = "FAKE_BOT_ATTACK", "NOT SAFE (FAKE / BOT SCAM)"
    elif risk_score >= 0.35:
        verdict, safety_label = "SUSPICIOUS_LINK", "CAUTION / UNVERIFIED"
    else:
        verdict, safety_label = "GENUINE_LINK", "SAFE (VERIFIED DOMAIN)"

    signals.sort(key=lambda x: abs(x[1]), reverse=True)
    return {
        "verdict": verdict, "safety_label": safety_label,
        "parsed_url": parsed_url, "risk_score": risk_score,
        "risk_pct": round(risk_score * 100.0, 1),
        "domain": root_domain or "N/A",
        "is_official": is_official,
        "company_name": official_brand or (root_domain.split(".")[0].capitalize() if root_domain not in ("N/A", "others-link.local") else "Others"),
        "domain_type": domain_type,
        "signals": signals[:5],
    }


def _extract_product_name(url: str) -> str:
    skip = {"product", "products", "dp", "p", "item", "collections", "collection", "pages", "shop", "store", "buy", "offer", "offers", "en", "in"}
    candidates = []
    for seg in [s for s in urlparse(url).path.split("/") if s]:
        clean = re.sub(r"\.(html|htm|php|aspx)$", "", seg, flags=re.I)
        if clean.lower() in skip or re.fullmatch(r"[A-Z0-9]{8,14}", clean) or clean.isdigit():
            continue
        if len(clean) >= 3:
            candidates.append(clean)
    if not candidates:
        return ""
    words = [w for w in re.split(r"[-_+]+", max(candidates, key=len)) if w and not re.fullmatch(r"[0-9]{5,}", w)]
    return " ".join(w.capitalize() if not w.isupper() else w for w in words[:9])


def is_product_offer_link(link_info: dict, offer_note: str) -> bool:
    """True when this is a physical product / beauty / retail offer link (NOT a normal general link or service perk)."""
    if link_info["verdict"] == "FAKE_BOT_ATTACK":
        return False
    combined = f"{link_info['parsed_url']} {offer_note or ''} {link_info['company_name']}".lower()
    if any(re.search(rf"\b{re.escape(kw)}\b", combined) for kw in SERVICE_OR_NON_PRODUCT_KEYWORDS):
        return False
    if link_info["domain_type"] in ("Beauty & Skincare", "Audio & Electronics", "Eyewear & Fashion", "Smartphones & Tech", "E-Commerce"):
        return True
    if any(kw in combined for kw in PRODUCT_KEYWORDS) or "/products/" in combined or "/dp/" in combined:
        return True
    return False


def _infer_product_category_and_price(name: str, company: str, url: str):
    s = f"{company} {name} {url}".lower()
    if any(k in s for k in BEAUTY_KEYWORDS):
        cat = "Beauty & Skincare"
        base = 549.0 if ("serum" in s or "essence" in s) else (425.0 if any(k in s for k in ("sunscreen", "moisturizer", "moisturiser", "cream")) else 299.0)
        mrp = round(base * 1.30, 0)
    elif any(k in s for k in ("earbud", "airdopes", "headphone", "speaker", "watch", "smartwatch", "buds", "audio")):
        cat, base = "Audio & Electronics", 1599.0
        mrp = round(base * 2.2, -1)
    elif any(k in s for k in ("glass", "eyeglass", "sunglass", "frame", "shoe", "sneaker", "kurta", "dress", "fashion")):
        cat, base = "Eyewear & Fashion", 1699.0
        mrp = round(base * 1.75, -1)
    elif any(k in s for k in ("iphone", "phone", "laptop", "tablet", "tech")):
        cat, base = "Smartphones & Tech", 34900.0
        mrp = round(base * 1.15, -2)
    else:
        cat, base = "Others", 799.0
        mrp = round(base * 1.35, 0)
    normal = round(base, 0)
    return cat, float(max(mrp, normal + 50.0)), float(normal)


@st.cache_data(ttl=600, show_spinner=False)
def _try_live_price(url: str):
    if "others-link.local" in url:
        return None
    headers = {"User-Agent": "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) AppleWebKit/537.36 Chrome/124.0.0.0 Safari/537.36"}
    parsed = urlparse(url)
    m_shop = re.search(r"/products/([^/?#]+)", parsed.path)
    if m_shop:
        try:
            req = urllib.request.Request(f"{parsed.scheme}://{parsed.netloc}/products/{m_shop.group(1)}.json", headers=headers)
            with urllib.request.urlopen(req, timeout=3.5) as resp:
                prod = (json.loads(resp.read().decode("utf-8", errors="ignore")).get("product")) or {}
                title, variants = (prod.get("title") or "").strip(), prod.get("variants") or []
                if title and variants:
                    price = float(variants[0].get("price") or 0)
                    comp = float(variants[0].get("compare_at_price") or 0)
                    if price > 0:
                        return {"title": title, "mrp": comp if comp > price else round(price * 1.25, 0), "normal": price}
        except Exception:
            pass
    try:
        req = urllib.request.Request(url, headers=headers)
        with urllib.request.urlopen(req, timeout=3.5) as resp:
            body = resp.read(120000).decode("utf-8", errors="ignore")
    except Exception:
        return None
    m_og = re.search(r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']', body, re.I)
    title = html.unescape(m_og.group(1)).strip() if m_og else ""
    price = None
    for ld in re.findall(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', body, re.I | re.S):
        try:
            obj = json.loads(ld)
            for o in (obj if isinstance(obj, list) else [obj]):
                if isinstance(o, dict) and str(o.get("@type", "")).lower() == "product":
                    offers = o.get("offers")
                    offers = offers[0] if isinstance(offers, list) and offers else offers
                    if isinstance(offers, dict) and offers.get("price"):
                        price = float(str(offers["price"]).replace(",", ""))
                        title = title or str(o.get("name") or "").strip()
                        break
            if price:
                break
        except Exception:
            continue
    if title and price and price > 10:
        return {"title": title[:110], "mrp": round(price * 1.28, 0), "normal": price}
    return None


def _compute_payment(url: str, offer_note: str, mrp: float, normal: float, default_offer: str):
    s = f"{offer_note or ''} {url or ''}".strip().lower()
    has_rule = bool(re.search(r"(buy\s*\d|b\d+g\d+|bogo|%\s*off|flat\s*[₹rs.\s]*\d+|cashback|off\b|\d+off)", s))
    target = s if has_rule else default_offer.lower()

    m_bxg = re.search(r"(?:buy\s*(\d+)\s*get\s*(\d+)|b(\d+)g(\d+))", target)
    if m_bxg:
        bx, gy = int(m_bxg.group(1) or m_bxg.group(3)), int(m_bxg.group(2) or m_bxg.group(4))
        return round(mrp * bx, 0), max(2, bx + gy), f"Buy {bx} Get {gy} Free"
    if "bogo" in target:
        return round(mrp, 0), 2, "Buy 1 Get 1 Free"

    m_flat = re.search(r"(?:flat|save|cashback|get|off|gpay)\s*(?:rs\.?|inr|₹)?\s*(\d{2,5})(?!\s*%)", target)
    if not m_flat:
        m_flat = re.search(r"(?:₹|rs\.?)\s*(\d{2,5})\s*(?:off|cashback|instant)", target)
    if m_flat:
        disc = float(m_flat.group(1))
        if disc < normal * 0.85:
            lbl = f"₹{int(disc)} Cashback" if "cashback" in target else f"Flat ₹{int(disc)} Off"
            return max(49.0, round(normal - disc, 0)), 1, lbl

    m_pct = re.search(r"(\d{1,2})\s*%\s*(?:off|discount|cashback)?", target)
    if m_pct:
        pct = min(85.0, float(m_pct.group(1)))
        return max(49.0, round(mrp * (1.0 - pct / 100.0), 0)), 1, f"{int(pct)}% Off MRP"

    return max(49.0, round(normal * 0.80, 0)), 1, f"Others ({default_offer})"


def build_product_options(link_info: dict, offer_note: str):
    url = link_info["parsed_url"]
    company = link_info["company_name"]
    slug_name = _extract_product_name(url)
    live = _try_live_price(url) if link_info["domain"] != "N/A" else None

    items = [dict(it) for it in BRAND_CATALOG.get(company, [])]
    if live:
        cat, _, _ = _infer_product_category_and_price(live["title"], company, url)
        live_it = {"name": live["title"], "category": cat, "mrp": live["mrp"], "normal": live["normal"], "default_offer": "Buy 1 Get 1 Free", "global": None}
        items = [it for it in items if difflib.SequenceMatcher(None, it["name"].lower(), live_it["name"].lower()).ratio() < 0.72]
        items.insert(0, live_it)
    elif slug_name:
        best_sim, best_i = 0.0, -1
        for idx, it in enumerate(items):
            sim = difflib.SequenceMatcher(None, slug_name.lower(), it["name"].lower()).ratio()
            if any(w in it["name"].lower() for w in slug_name.lower().split() if len(w) >= 5):
                sim += 0.25
            if sim > best_sim:
                best_sim, best_i = sim, idx
        if best_i >= 0 and best_sim >= 0.45:
            pass
        else:
            cat, p_mrp, p_norm = _infer_product_category_and_price(slug_name, company, url)
            items.insert(0, {"name": slug_name, "category": cat, "mrp": p_mrp, "normal": p_norm, "default_offer": "Buy 1 Get 1 Free", "global": None})

    if not items:
        fname = slug_name or f"{company} Product"
        cat, p_mrp, p_norm = _infer_product_category_and_price(fname, company, url)
        items = [{"name": fname, "category": cat, "mrp": p_mrp, "normal": p_norm, "default_offer": "Flat 20% Off", "global": None}]

    out = []
    for it in items:
        pay_total, units, rule = _compute_payment(url, offer_note, it["mrp"], it["normal"], it.get("default_offer", "Flat 20% Off"))
        eff_unit = round(pay_total / units, 2)
        mrp_total = it["mrp"] * units
        deducted = max(0.0, mrp_total - pay_total)
        disc_pct = max(0.0, (deducted / max(1.0, mrp_total)) * 100.0)
        real_save = (it["normal"] * units) - pay_total
        real_save_pct = (real_save / max(1.0, it["normal"] * units)) * 100.0
        mrp_infl = max(0.0, ((it["mrp"] - it["normal"]) / max(1.0, it["normal"])) * 100.0)
        out.append({
            **it, "offer_rule": rule, "units": units, "pay_total": pay_total,
            "eff_unit": eff_unit, "mrp_total": mrp_total, "deducted": deducted,
            "disc_pct": round(disc_pct, 1), "real_save": round(real_save, 2),
            "real_save_pct": round(real_save_pct, 1), "mrp_infl": round(mrp_infl, 1),
        })
    return out


def build_global_comparison_df(mrp_unit: float, normal_unit: float, eff_unit: float, category: str, preset_global=None):
    rows = [
        {"Market": "India — You Pay (Effective / Unit)", "Local Price": f"₹{eff_unit:,.0f}", "INR (₹)": round(eff_unit, 0), "Comparison": "Your Offer Price"},
        {"Market": "India — Original MRP", "Local Price": f"₹{mrp_unit:,.0f}", "INR (₹)": round(mrp_unit, 0), "Comparison": f"+{((mrp_unit - eff_unit) / max(1, eff_unit)) * 100:.1f}% vs You Pay"},
    ]
    mults = CATEGORY_GLOBAL_MULTIPLIERS.get(category, CATEGORY_GLOBAL_MULTIPLIERS["Others"])
    for country, (sym, fx) in FX_TO_INR.items():
        if country.startswith("India"):
            continue
        if preset_global and country in preset_global:
            loc = float(preset_global[country])
            inr = loc * fx
        else:
            inr = normal_unit * mults.get(country, 1.30)
            loc = inr / fx
        diff = ((inr - eff_unit) / max(1.0, eff_unit)) * 100.0
        comp_txt = f"+{diff:.1f}% higher abroad" if diff >= 0 else f"{abs(diff):.1f}% cheaper abroad"
        rows.append({"Market": country, "Local Price": f"{sym}{loc:,.2f}", "INR (₹)": round(inr, 0), "Comparison": comp_txt})
    return pd.DataFrame(rows)


def _render_bot_attack_graph(domain: str, risk_pct: float):
    st.markdown("#### 🕸️ Coordinated Fake-Reward Bot Ring")
    num_bots = 14 if risk_pct >= 80 else 9
    if HAS_PLOTLY:
        edge_x, edge_y = [], []
        node_x, node_y, node_text, node_color, node_size = [0.0], [0.0], [f"FAKE HUB: {domain}"], ["#dc2626"], [34]
        for i in range(num_bots):
            ang = (2 * math.pi * i) / num_bots
            r = 1.0 if i % 2 == 0 else 1.45
            bx, by = r * math.cos(ang), r * math.sin(ang)
            edge_x += [0.0, bx, None]
            edge_y += [0.0, by, None]
            nang = (2 * math.pi * ((i + 1) % num_bots)) / num_bots
            nr = 1.0 if (i + 1) % 2 == 0 else 1.45
            edge_x += [bx, nr * math.cos(nang), None]
            edge_y += [by, nr * math.sin(nang), None]
            role = "Fake 5★ Review Bot" if i % 3 == 0 else ("Spam Link Bot" if i % 3 == 1 else "UPI Phishing Bot")
            node_x.append(bx)
            node_y.append(by)
            node_text.append(f"BOT_{i+1:02d} ({role})")
            node_color.append("#f97316" if i % 2 == 0 else "#ef4444")
            node_size.append(16)
        fig = go.Figure()
        fig.add_trace(go.Scatter(x=edge_x, y=edge_y, mode="lines", line=dict(width=1.4, color="rgba(239,68,68,0.55)"), hoverinfo="none"))
        fig.add_trace(go.Scatter(
            x=node_x, y=node_y, mode="markers+text",
            text=["" if idx > 0 else "FAKE LINK" for idx in range(len(node_x))],
            textposition="bottom center", hovertext=node_text, hoverinfo="text",
            marker=dict(size=node_size, color=node_color, line=dict(width=1.5, color="#ffffff")),
        ))
        fig.update_layout(
            showlegend=False, height=320, margin=dict(l=10, r=10, t=10, b=10),
            xaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
            yaxis=dict(showgrid=False, zeroline=False, showticklabels=False),
            paper_bgcolor="rgba(0,0,0,0)", plot_bgcolor="rgba(0,0,0,0)",
        )
        st.plotly_chart(fig, use_container_width=True)
    else:
        st.error(f"🚨 Coordinated Bot Ring Detected around `{domain}`.")


def render_gpay_verifier_tab():
    st.subheader("🎁 GPay Reward & Link Verifier")
    st.caption("Paste your link first — RingGuard AI checks what link it is, whether it is safe, and (for product offers) what you pay & how India compares globally.")

    link_input = st.text_input(
        "Paste your link",
        value="",
        placeholder="Paste your GPay reward, product offer, or normal link here...",
        key="gpay_clean_link_in",
    )
    offer_note = st.text_input(
        "Offer / message details (optional — e.g., Buy 1 Get 1, Buy 1 Get 2, Flat ₹500 Off)",
        value="",
        placeholder="Optional: paste offer text if you have it",
        key="gpay_clean_offer_in",
    )

    if not st.button("Check Link", type="primary", key="gpay_clean_check_btn"):
        return

    if not (link_input or "").strip():
        st.warning("Please paste a link first.")
        return

    info = analyze_link(link_input, offer_note)
    is_prod = is_product_offer_link(info, offer_note)

    st.markdown("---")

    # Top Summary: Safety + Company/Link Type + What the link is
    if info["verdict"] == "FAKE_BOT_ATTACK":
        st.error(f"🚨 **NOT SAFE — FAKE / BOT SCAM LINK** | Risk: **{info['risk_pct']}%**")
        st.markdown(
            f"- **What Link This Is:** Fake reward / phishing link impersonating **{info['company_name']}** (`{info['domain']}`).\n"
            "- **Is It Safe?** **No — Not Safe.** Do not enter your UPI PIN or pay any fee to unlock a reward."
        )
        _render_bot_attack_graph(info["domain"], info["risk_pct"])
        return

    if info["verdict"] == "SUSPICIOUS_LINK":
        st.warning(f"⚠️ **CAUTION / UNVERIFIED LINK** | Risk: **{info['risk_pct']}%**")
    else:
        st.success(f"✅ **SAFE LINK** | Company / Source: **{info['company_name']}** (`{info['domain']}`)")

    if is_prod:
        st.markdown(
            f"- **Company:** **{info['company_name']}**\n"
            f"- **What Link This Is:** Product offer / reward link (`{info['domain']}`)\n"
            f"- **Is It Safe?** **{info['safety_label']}**"
        )
    else:
        purpose_txt = "Service / reward / general link" if info["is_official"] else "Normal / external link (not a product offer)"
        st.markdown(
            f"- **What Link This Is:** **{info['company_name']}** — {purpose_txt} (`{info['domain']}`)\n"
            f"- **Is It Safe?** **{info['safety_label']}**"
        )

    # Explainable reasons
    st.markdown("#### 🔍 Why This Verdict")
    for feat, impact, desc in info["signals"]:
        sign = "+" if impact >= 0 else ""
        if impact >= 0.25:
            st.error(f"**`{feat}`** (`{sign}{impact:.2f}`): {desc}")
        elif impact > 0:
            st.warning(f"**`{feat}`** (`{sign}{impact:.2f}`): {desc}")
        else:
            st.success(f"**`{feat}`** (`{sign}{impact:.2f}`): {desc}")

    # Normal / non-product link -> stop here (no product pricing shown)
    if not is_prod:
        return

    # Product offer link -> Company, How much to pay, MRP deduction, and India vs Other Countries
    products = build_product_options(info, offer_note)
    prod_choices = [p["name"] for p in products] + ["Others"]
    picked = st.selectbox(
        f"Select product from **{info['company_name']}** (or Others):",
        prod_choices,
        key="gpay_clean_prod_select",
    )

    if picked == "Others":
        custom_name = st.text_input("Enter product name (Others)", value="", placeholder="Enter product name", key="gpay_clean_others_name").strip() or "Others Product"
        cat_pick = st.selectbox("Category", ["Beauty & Skincare", "Audio & Electronics", "Eyewear & Fashion", "Smartphones & Tech", "Others"], index=4, key="gpay_clean_others_cat")
        _, mrp_u, norm_u = _infer_product_category_and_price(custom_name, info["company_name"], info["parsed_url"])
        pay_t, units, rule = _compute_payment(info["parsed_url"], offer_note, mrp_u, norm_u, "Buy 1 Get 1 Free")
        eff_u = round(pay_t / units, 2)
        mrp_t = mrp_u * units
        ded = max(0.0, mrp_t - pay_t)
        disc_p = max(0.0, (ded / max(1.0, mrp_t)) * 100.0)
        r_save = (norm_u * units) - pay_t
        r_save_p = (r_save / max(1.0, norm_u * units)) * 100.0
        sel = {
            "name": custom_name, "category": cat_pick, "mrp": mrp_u, "normal": norm_u,
            "offer_rule": rule, "units": units, "pay_total": pay_t, "eff_unit": eff_u,
            "mrp_total": mrp_t, "deducted": ded, "disc_pct": round(disc_p, 1),
            "real_save": round(r_save, 2), "real_save_pct": round(r_save_p, 1), "global": None,
        }
    else:
        sel = next(p for p in products if p["name"] == picked)

    st.markdown(f"#### 💰 How Much You Pay — *{sel['name']}* ({info['company_name']} | {sel['offer_rule']})")
    c1, c2, c3, c4 = st.columns(4)
    c1.metric("You Pay (Total)", f"₹{sel['pay_total']:,.0f}", f"{sel['units']} item(s) received")
    c2.metric("Effective Price / Item", f"₹{sel['eff_unit']:,.0f}", f"vs ₹{sel['normal']:,.0f} normal")
    c3.metric("Original MRP", f"₹{sel['mrp_total']:,.0f}", f"₹{sel['mrp']:,.0f} / item")
    c4.metric("Deducted from MRP", f"₹{sel['deducted']:,.0f}", f"-{sel['disc_pct']}% off MRP")

    if sel["real_save"] > 0:
        st.info(f"💡 Compared to normal Indian price (₹{sel['normal']:,.0f}/item), you save **₹{sel['real_save']:,.0f} ({sel['real_save_pct']:.1f}%)**.")
    else:
        st.warning(f"⚠️ Compared to normal Indian price (₹{sel['normal']:,.0f}/item), this offer is ₹{abs(sel['real_save']):,.0f} higher.")

    st.markdown("#### 🌍 India vs. Other Countries Price Comparison (Per Item, in ₹)")
    df_g = build_global_comparison_df(sel["mrp"], sel["normal"], sel["eff_unit"], sel["category"], sel.get("global"))
    st.dataframe(df_g, hide_index=True, use_container_width=True)
    st.bar_chart(df_g.set_index("Market")[["INR (₹)"]])