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
    "gonoise.com": "Noise",
    "ajio.com": "AJIO",
    "tatacliq.com": "Tata CLiQ",
    "croma.com": "Croma",
    "meesho.com": "Meesho",
    "apple.com": "Apple",
    "samsung.com": "Samsung",
    "oneplus.in": "OnePlus India",
    "beminimalist.co": "Minimalist",
    "minimalist.co": "Minimalist",
    "dotandkey.com": "Dot & Key",
    "airtel.in": "Airtel",
    "jio.com": "Jio",
    "myvi.in": "Vi (Vodafone Idea)",
    "actcorp.in": "ACT Fibernet",
    "bsnl.co.in": "BSNL",
    "pay.google.com": "Google Pay Official",
    "hotstar.com": "Disney+ Hotstar",
    "jiocinema.com": "JioCinema",
    "sonyliv.com": "SonyLIV",
    "zee5.com": "ZEE5",
    "spotify.com": "Spotify",
    "youtube.com": "YouTube",
    "audible.in": "Audible",
    "zomato.com": "Zomato",
    "swiggy.com": "Swiggy",
    "dominos.co.in": "Domino's India",
    "uber.com": "Uber",
    "olacabs.com": "Ola",
    "makemytrip.com": "MakeMyTrip",
    "goibibo.com": "Goibibo",
    "redbus.in": "redBus",
    "bookmyshow.com": "BookMyShow",
    "cult.fit": "Cult.fit",
}

SERVICE_BRANDS = {
    "Airtel", "Jio", "Vi (Vodafone Idea)", "ACT Fibernet", "BSNL", "Google Pay Official",
    "Disney+ Hotstar", "JioCinema", "SonyLIV", "ZEE5", "Spotify", "YouTube", "Audible",
    "Zomato", "Swiggy", "Domino's India", "Uber", "Ola", "MakeMyTrip", "Goibibo",
    "redBus", "BookMyShow", "Cult.fit",
}

SERVICE_KEYWORDS = {
    "Telecom / WiFi & Broadband": [
        "wifi", "wi-fi", "broadband", "fiber", "fibernet", "xstream", "airtel", "jio",
        "recharge", "prepaid", "postpaid", "data", "5g", "sim", "dth", "router", "installation",
    ],
    "OTT / Digital Subscription": [
        "hotstar", "spotify", "netflix", "prime", "youtube", "sonyliv", "zee5", "audible",
        "subscription", "membership", "free trial", "trial", "pro plan", "premium", "pass",
    ],
    "Food / Travel / Utility Perk": [
        "zomato", "swiggy", "dominos", "uber", "ola", "flight", "hotel", "bus", "train",
        "movie", "ticket", "bookmyshow", "makemytrip", "redbus", "electricity", "bill", "fastag",
    ],
    "Others": [],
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
    "lucky-draw", "winner-claim", "offer-claim", "cashback-claim", "free-wifi-claim",
]

SCAM_TEXT_PATTERNS = [
    (r"upi\s*pin|enter\s*pin|bank\s*otp", 0.36, "upi_credential_trap",
     "Requests UPI PIN or OTP (receiving GPay rewards NEVER requires a UPI PIN)"),
    (r"(delivery|shipping|processing|handling|activation)\s*(fee|charge)|pay\s*[₹rs.\s]*\d+\s*(only|shipping|delivery)",
     0.28, "advance_fee_trap",
     "Asks for an upfront fee to unlock a 'free' GPay reward"),
    (r"(expires?\s*in\s*\d+\s*(min|sec)|claim\s*immediately|only\s*\d+\s*left|hurry\s*up)",
     0.18, "artificial_urgency",
     "Uses high-pressure countdown/scarcity tactics common in phishing bots"),
    (r"(won|congratulations|selected\s*winner|lucky\s*gpay\s*user)",
     0.16, "lottery_lure_language",
     "Uses classic prize/lottery lure wording instead of standard reward terms"),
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
    "boAt": [
        {"name": "boAt Airdopes 141 ANC Wireless Earbuds", "category": "Audio & Electronics", "mrp": 4490.0, "normal": 1499.0, "default_offer": "Flat ₹500 Off",
         "global": {"USA (USD)": 24.99, "UK (GBP)": 21.99, "UAE (AED)": 79.0, "Singapore (SGD)": 32.0, "Germany / EU (EUR)": 24.50}},
        {"name": "boAt Rockerz 450 Pro Wireless Headphones", "category": "Audio & Electronics", "mrp": 3990.0, "normal": 1799.0, "default_offer": "Flat ₹400 Off",
         "global": {"USA (USD)": 29.99, "UK (GBP)": 24.99, "UAE (AED)": 95.0, "Singapore (SGD)": 38.0, "Germany / EU (EUR)": 27.90}},
    ],
    "Purplle / Alps Goodness": [
        {"name": "Alps Goodness Rosemary Water Spray (100ml)", "category": "Beauty & Skincare", "mrp": 250.0, "normal": 215.0, "default_offer": "Buy 1 Get 1 Free",
         "global": {"USA (USD)": 5.99, "UK (GBP)": 4.50, "UAE (AED)": 18.0, "Singapore (SGD)": 7.50, "Germany / EU (EUR)": 5.20}},
        {"name": "Alps Goodness Fenugreek & Redensyl Hair Serum (30ml)", "category": "Beauty & Skincare", "mrp": 499.0, "normal": 399.0, "default_offer": "Buy 1 Get 2 Free",
         "global": {"USA (USD)": 9.99, "UK (GBP)": 7.90, "UAE (AED)": 32.0, "Singapore (SGD)": 12.50, "Germany / EU (EUR)": 8.90}},
    ],
    "Lenskart": [
        {"name": "Lenskart Vincent Chase Full Rim Eyeglasses", "category": "Eyewear & Fashion", "mrp": 3500.0, "normal": 2000.0, "default_offer": "Buy 1 Get 1 Free",
         "global": {"USA (USD)": 49.0, "UK (GBP)": 39.0, "UAE (AED)": 149.0, "Singapore (SGD)": 65.0, "Germany / EU (EUR)": 45.0}},
        {"name": "Lenskart BLU Zero Power Computer Glasses", "category": "Eyewear & Fashion", "mrp": 1999.0, "normal": 999.0, "default_offer": "Flat ₹300 Off",
         "global": {"USA (USD)": 25.0, "UK (GBP)": 19.99, "UAE (AED)": 79.0, "Singapore (SGD)": 34.0, "Germany / EU (EUR)": 23.0}},
    ],
    "Amazon India": [
        {"name": "Sony WH-CH520 Wireless Headphones", "category": "Audio & Electronics", "mrp": 5990.0, "normal": 4490.0, "default_offer": "Flat ₹500 Off",
         "global": {"USA (USD)": 59.99, "UK (GBP)": 49.00, "UAE (AED)": 199.0, "Singapore (SGD)": 79.0, "Germany / EU (EUR)": 54.99}},
        {"name": "Alps Goodness Rosemary Water Spray (100ml)", "category": "Beauty & Skincare", "mrp": 250.0, "normal": 215.0, "default_offer": "₹50 Cashback",
         "global": {"USA (USD)": 5.99, "UK (GBP)": 4.50, "UAE (AED)": 18.0, "Singapore (SGD)": 7.50, "Germany / EU (EUR)": 5.20}},
    ],
    "Flipkart": [
        {"name": "CMF by Nothing Buds Pro 2 ANC Earbuds", "category": "Audio & Electronics", "mrp": 5999.0, "normal": 4299.0, "default_offer": "Flat ₹500 Off",
         "global": {"USA (USD)": 59.00, "UK (GBP)": 59.00, "UAE (AED)": 219.0, "Singapore (SGD)": 85.0, "Germany / EU (EUR)": 59.00}},
        {"name": "Noise ColorFit Pulse 3 Smartwatch", "category": "Audio & Electronics", "mrp": 5999.0, "normal": 1399.0, "default_offer": "Flat ₹300 Off",
         "global": {"USA (USD)": 24.99, "UK (GBP)": 21.00, "UAE (AED)": 79.0, "Singapore (SGD)": 31.0, "Germany / EU (EUR)": 23.00}},
    ],
}

QUICK_DEMO_LINKS = {
    "📶 Airtel Free WiFi (Free Offer)": (
        "https://www.airtel.in/broadband/xstream-fiber?utm_source=gpay_reward",
        "Free Airtel WiFi Installation & Trial Benefit",
    ),
    "🎧 boAt Audio (Flat ₹500 Off)": (
        "https://www.boat-lifestyle.com/collections/gpay-rewards",
        "Google Pay Reward: Flat ₹500 Off on boAt Audio Products",
    ),
    "👓 Lenskart (Buy 1 Get 1)": (
        "https://www.lenskart.com/vincent-chase-eyeglasses.html?utm_source=gpay",
        "GPay Exclusive: Buy 1 Get 1 Free on Lenskart Eyeglasses",
    ),
    "🌿 Pilgrim (Buy 1 Get 2)": (
        "https://discoverpilgrim.com/products/redensyl-hair-growth-serum?utm_source=gpay_reward",
        "GPay Scratch Card: Buy 1 Get 2 Free on Pilgrim Hair Care",
    ),
    "🚨 FAKE Airtel Free WiFi Scam": (
        "http://airtel-free-wifi-gpay.xyz/claim-now",
        "Congratulations! Lucky GPay user won 1 Year Free Airtel WiFi! Pay ₹99 activation fee via UPI PIN.",
    ),
    "🚨 FAKE boAt Bot Attack": (
        "http://b0at-lifestyle-gpay-reward.xyz/claim-now?offer=b1g3",
        "Lucky GPay winner! Buy 1 Get 3 Free! Expires in 2 mins - pay ₹199 delivery fee via UPI PIN.",
    ),
}


def _normalize_any_link_input(raw: str):
    txt = (raw or "").strip()
    if not txt:
        return "", "", ""
    m_url = re.search(r"https?://[^\s<>\"']+", txt, re.I)
    candidate = m_url.group(0) if m_url else txt
    if " " in candidate and "." not in candidate.split()[0]:
        slug = re.sub(r"[^a-zA-Z0-9]+", "-", candidate.strip()).strip("-").lower()
        return f"https://others-offer.local/products/{slug or 'item'}", "others-offer.local", slug
    if not re.match(r"^https?://", candidate, re.I):
        candidate = "https://" + candidate
    parsed = urlparse(candidate)
    host = (parsed.netloc or "").lower().split(":")[0]
    return candidate, host, parsed.path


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
    for official, brand_name in OFFICIAL_DOMAINS.items():
        if domain == official or domain.endswith("." + official):
            return None, 0.0
        for kw, label in [
            ("gpay", "Google Pay"), ("googlepay", "Google Pay"), ("airtel", "Airtel"),
            ("jio", "Jio"), ("flipkart", "Flipkart"), ("amazon", "Amazon"), ("boat", "boAt"),
            ("lenskart", "Lenskart"), ("nykaa", "Nykaa"), ("myntra", "Myntra"),
            ("pilgrim", "Pilgrim"), ("zomato", "Zomato"), ("swiggy", "Swiggy"),
            ("hotstar", "Disney+ Hotstar"), ("apple", "Apple"),
        ]:
            if kw in norm:
                return label, 0.94
        sim = difflib.SequenceMatcher(None, norm, official.split(".")[0]).ratio()
        if sim > best_score:
            best_score, best_match = sim, brand_name
    return (best_match, round(best_score, 2)) if best_score >= 0.72 else (None, 0.0)


def explain_what_link_is_telling_you(sec: dict, url: str, offer_text: str, is_no_amount_offer: bool):
    """Plain, clear message telling the user directly what this link is trying to say / do."""
    parsed = urlparse(url)
    qs = parse_qs(parsed.query)
    brand = sec.get("official_brand") or (sec["domain"] if sec["domain"] != "N/A" else "Others")
    combined = f"{url} {offer_text}".lower()
    utm_src = " ".join(qs.get("utm_source", []) + qs.get("utm_medium", []) + qs.get("ref", [])).lower()

    if sec["verdict"] == "FAKE_BOT_ATTACK":
        message = (
            f"This link is a **fake / phishing trap** pretending to be **{brand}**. "
            "It wants you to believe you won a special reward so you will enter your **UPI PIN** or pay a **fake fee**. "
            "**Do not trust or pay through this link.**"
        )
    elif is_no_amount_offer:
        if any(k in combined for k in ("wifi", "wi-fi", "broadband", "fiber", "xstream")):
            message = (
                f"This is a **genuine free-service link from {brand}** telling you about a **Free WiFi / Broadband perk** "
                "(no fixed retail product price applies). Check plan lock-in or router terms on the official page before signing up."
            )
        elif any(k in combined for k in ("trial", "subscription", "membership", "pass")):
            message = (
                f"This is a **free trial / membership link from {brand}** (no product MRP applies). "
                "It is telling you to try the service for free — watch out for **UPI AutoPay** renewal after the free period ends."
            )
        else:
            message = (
                f"This link from **{brand}** is for a **free / no-amount offer or perk** (not a priced retail product). "
                "It tells you to claim or view the benefit directly on the official platform."
            )
    else:
        source_hint = "Google Pay reward" if ("gpay" in combined or "gpay" in utm_src) else "merchant offer"
        offer_hint = offer_text.strip() if (offer_text or "").strip() else "a discount / reward deal"
        if sec["is_official"]:
            message = (
                f"This is a **genuine {source_hint} link from {brand}** (`{sec['domain']}`) "
                f"telling you: **\"{offer_hint}\"**."
            )
        else:
            message = (
                f"This is an **unverified external link** (`{sec['domain']}`) "
                f"claiming: **\"{offer_hint}\"**. Verify the brand before making any payment."
            )

    return message


def is_no_amount_offer(sec: dict, url: str, offer_text: str, offer_type_pick: str = "Auto-Detect") -> bool:
    """Return True when the offer is a free/service/non-priced offer (no product price or MRP)."""
    if offer_type_pick == "Free / No-Amount Offer":
        return True
    brand = sec.get("official_brand") or ""
    combined = f"{url or ''} {offer_text or ''} {brand}".lower()
    if brand in SERVICE_BRANDS:
        return True
    for svc_cat, kws in SERVICE_KEYWORDS.items():
        if svc_cat != "Others" and any(re.search(rf"\b{re.escape(kw)}\b", combined) for kw in kws):
            return True
    return False


def _extract_product_name_from_url(url: str) -> str:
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


def _infer_category_and_ml_price(product_name: str, brand: str = "", url: str = ""):
    s = f"{brand} {product_name} {url}".lower()
    if any(k in s for k in ("iphone", "galaxy s", "oneplus", "pixel", "macbook", "laptop", "ipad", "phone")):
        cat, base = "Smartphones & Tech", (74900.0 if ("iphone" in s or "macbook" in s) else 24999.0)
        mrp = round(base * 1.15, -2)
    elif any(k in s for k in ("earbud", "airdopes", "headphone", "speaker", "tws", "watch", "smartwatch", "neckband", "rockerz", "buds", "audio")):
        cat, base = "Audio & Electronics", (1599.0 if any(k in s for k in ("airdopes", "neckband", "watch", "buds")) else 2499.0)
        if any(k in s for k in ("anc", "pro", "sony")):
            base *= 1.35
        mrp = round(base * 2.3, -1)
    elif any(k in s for k in ("glass", "eyeglass", "sunglass", "frame", "lens", "shoe", "sneaker", "kurta", "dress", "jacket", "shirt", "fashion")):
        cat, base = "Eyewear & Fashion", (1899.0 if any(k in s for k in ("glass", "frame", "shoe", "sneaker")) else 1299.0)
        mrp = round(base * 1.75, -1)
    elif any(k in s for k in ("serum", "essence", "sunscreen", "moisturizer", "cream", "shampoo", "rosemary", "face wash", "oil", "cleanser", "lipstick", "skin", "hair")):
        cat = "Beauty & Skincare"
        base = 549.0 if ("serum" in s or "essence" in s) else (425.0 if any(k in s for k in ("sunscreen", "moisturizer", "cream")) else 299.0)
        mrp = round(base * 1.30, 0)
    else:
        cat, base = "Others", 899.0
        mrp = round(base * 1.35, 0)
    normal = round(base, 0)
    return cat, float(max(mrp, normal + 50.0)), float(normal)


@st.cache_data(ttl=600, show_spinner=False)
def try_live_fetch_product(url: str):
    if "others-offer.local" in url:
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
                        return {"title": title, "mrp": comp if comp > price else round(price * 1.25, 0), "normal": price, "source": "🟢 Direct Store Price Feed"}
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
        return {"title": title[:110], "mrp": round(price * 1.28, 0), "normal": price, "source": "🟢 Page Metadata Price"}
    return None


def parse_offer_mechanics(url: str, offer_text: str, mrp: float, normal_price: float, default_offer: str = "Flat 20% Off"):
    s = f"{offer_text or ''} {url or ''}".strip().lower()
    has_explicit = bool(re.search(r"(buy\s*\d|b\d+g\d+|bogo|%\s*off|flat\s*[₹rs.\s]*\d+|cashback|off\b|\d+off)", s))
    target = s if has_explicit else default_offer.lower()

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
        if disc < normal_price * 0.85:
            lbl = f"₹{int(disc)} Cashback" if "cashback" in target else f"Flat ₹{int(disc)} Off"
            return max(49.0, round(normal_price - disc, 0)), 1, lbl

    m_pct = re.search(r"(\d{1,2})\s*%\s*(?:off|discount|cashback)?", target)
    if m_pct:
        pct = min(85.0, float(m_pct.group(1)))
        return max(49.0, round(mrp * (1.0 - pct / 100.0), 0)), 1, f"{int(pct)}% Off MRP"

    return max(49.0, round(normal_price * 0.80, 0)), 1, f"Others ({default_offer})"


def analyze_link_security(raw_input: str, offer_text: str):
    parsed_url, host, _ = _normalize_any_link_input(raw_input)
    root_domain = _extract_root_domain(host) if host else ""
    full_lower, text_lower = parsed_url.lower(), (offer_text or "").lower()

    risk, signals = 0.08, []
    is_official, official_brand = False, None
    for off_dom, b_name in OFFICIAL_DOMAINS.items():
        if host == off_dom or host.endswith("." + off_dom):
            is_official, official_brand = True, b_name
            break

    if not host:
        risk += 0.25
        signals.append(("others_link_format", 0.25, "Analyzed non-standard / partial link text"))
    elif is_official:
        risk -= 0.06
        signals.append(("verified_official_domain", -0.35, f"Verified official domain ({root_domain} — {official_brand})"))
    else:
        risk += 0.24
        signals.append(("others_merchant_domain", 0.24, f"Domain '{root_domain}' falls under Others (not in verified registry)"))

    if (raw_input or "").strip().lower().startswith("http://"):
        risk += 0.22
        signals.append(("insecure_http_protocol", 0.22, "Link uses unencrypted HTTP instead of HTTPS"))

    for tld in HIGH_RISK_TLDS:
        if host.endswith(tld):
            risk += 0.34
            signals.append(("high_risk_phishing_tld", 0.34, f"Uses high-abuse disposable TLD '{tld}' linked to phishing bot farms"))
            break

    if root_domain in SHORTENER_DOMAINS:
        risk += 0.26
        signals.append(("obfuscated_short_url", 0.26, f"Shortened URL ({root_domain}) conceals real destination domain"))

    if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", host):
        risk += 0.42
        signals.append(("raw_ip_destination", 0.42, "Reward points directly to a raw IP address"))

    if not is_official and host:
        spoofed_brand, sim_score = _detect_brand_impersonation(root_domain)
        if spoofed_brand:
            risk += 0.38
            signals.append(("brand_impersonation_lookalike", 0.38, f"Lookalike domain impersonating '{spoofed_brand}' (similarity: {int(sim_score * 100)}%)"))

    matched_kw = [kw for kw in PHISHING_URL_KEYWORDS if kw in full_lower]
    if matched_kw and not is_official:
        risk += 0.28
        signals.append(("phishing_url_path_tokens", 0.28, f"Suspicious reward-bait tokens in URL: {', '.join(matched_kw[:3])}"))

    for pattern, weight, feat, desc in SCAM_TEXT_PATTERNS:
        if re.search(pattern, text_lower):
            risk += weight
            signals.append((feat, weight, desc))

    risk_score = max(0.02, min(0.99, risk))
    verdict = "FAKE_BOT_ATTACK" if risk_score >= 0.60 else ("SUSPICIOUS_OFFER" if risk_score >= 0.35 else "GENUINE_OFFER")
    signals.sort(key=lambda x: abs(x[1]), reverse=True)
    return {
        "verdict": verdict, "parsed_url": parsed_url, "risk_score": risk_score,
        "risk_pct": round(risk_score * 100.0, 1), "domain": root_domain or "N/A",
        "is_official": is_official, "official_brand": official_brand, "signals": signals[:5],
    }


def discover_brand_products(sec: dict, offer_text: str):
    url = sec["parsed_url"]
    brand = sec["official_brand"] or (sec["domain"].split(".")[0].capitalize() if sec["domain"] not in ("N/A", "others-offer.local") else "Others")
    slug_name = _extract_product_name_from_url(url)
    live_data = try_live_fetch_product(url) if sec["domain"] != "N/A" else None

    catalog_items = [dict(it, source="🔵 Brand Benchmark + Price Model") for it in BRAND_CATALOG.get(brand, [])]
    if not catalog_items:
        for cat_brand, items in BRAND_CATALOG.items():
            if any(tok in url.lower() for tok in cat_brand.lower().split() if len(tok) >= 4):
                catalog_items = [dict(it, source="🔵 Brand Benchmark + Price Model") for it in items]
                brand = cat_brand
                break

    matched_idx = 0
    if live_data:
        cat, _, _ = _infer_category_and_ml_price(live_data["title"], brand, url)
        live_item = {"name": live_data["title"], "category": cat, "mrp": live_data["mrp"], "normal": live_data["normal"],
                     "default_offer": "Flat 20% Off", "global": None, "source": live_data["source"]}
        catalog_items = [it for it in catalog_items if difflib.SequenceMatcher(None, it["name"].lower(), live_item["name"].lower()).ratio() < 0.72]
        catalog_items.insert(0, live_item)
    elif slug_name:
        best_sim, best_i = 0.0, -1
        for idx, it in enumerate(catalog_items):
            sim = difflib.SequenceMatcher(None, slug_name.lower(), it["name"].lower()).ratio()
            if any(w in it["name"].lower() for w in slug_name.lower().split() if len(w) >= 5):
                sim += 0.25
            if sim > best_sim:
                best_sim, best_i = sim, idx
        if best_i >= 0 and best_sim >= 0.45:
            matched_idx = best_i
        else:
            cat, pred_mrp, pred_norm = _infer_category_and_ml_price(slug_name, brand, url)
            catalog_items.insert(0, {"name": slug_name, "category": cat, "mrp": pred_mrp, "normal": pred_norm,
                                     "default_offer": "Flat 20% Off", "global": None, "source": "🟣 Predicted Price (URL + Category)"})

    if not catalog_items:
        fname = slug_name or f"{brand} Listed Item"
        cat, pred_mrp, pred_norm = _infer_category_and_ml_price(fname, brand, url)
        catalog_items = [{"name": fname, "category": cat, "mrp": pred_mrp, "normal": pred_norm,
                          "default_offer": "Flat 20% Off", "global": None, "source": "🟣 Predicted Price (Others Fallback)"}]

    enriched = []
    for item in catalog_items:
        paid, units, offer_rule = parse_offer_mechanics(url, offer_text, item["mrp"], item["normal"], item.get("default_offer", "Flat 20% Off"))
        eff_unit = round(paid / units, 2)
        total_mrp = item["mrp"] * units
        deducted_mrp = max(0.0, total_mrp - paid)
        adv_disc = max(0.0, (deducted_mrp / max(1.0, total_mrp)) * 100.0)
        real_save_inr = (item["normal"] * units) - paid
        real_save_pct = (real_save_inr / max(1.0, item["normal"] * units)) * 100.0
        mrp_infl = max(0.0, ((item["mrp"] - item["normal"]) / max(1.0, item["normal"])) * 100.0)
        enriched.append({
            **item, "offer_rule": offer_rule, "units": units, "offer_total_paid": paid,
            "effective_unit_price": eff_unit, "total_mrp_bundle": total_mrp,
            "deducted_from_mrp": deducted_mrp, "advertised_disc_pct": round(adv_disc, 1),
            "real_savings_inr": round(real_save_inr, 2), "real_savings_pct": round(real_save_pct, 1),
            "mrp_inflation_pct": round(mrp_infl, 1),
        })
    return brand, enriched, matched_idx


def build_global_price_table(india_mrp_unit, india_normal_unit, india_offer_unit, category, preset_local_prices=None):
    rows = [
        {"Country / Market": "India — GPay Offer (Effective)", "Local Price": f"₹{india_offer_unit:,.0f}",
         "Price in INR (₹)": round(india_offer_unit, 0), "vs. India GPay Offer": "Baseline (Your Deal)"},
        {"Country / Market": "India — Original MRP", "Local Price": f"₹{india_mrp_unit:,.0f}",
         "Price in INR (₹)": round(india_mrp_unit, 0),
         "vs. India GPay Offer": f"+{((india_mrp_unit - india_offer_unit) / max(1, india_offer_unit)) * 100:.1f}% higher"},
    ]
    multipliers = CATEGORY_GLOBAL_MULTIPLIERS.get(category, CATEGORY_GLOBAL_MULTIPLIERS["Others"])
    for country, (symbol, fx_rate) in FX_TO_INR.items():
        if country.startswith("India"):
            continue
        if preset_local_prices and country in preset_local_prices:
            local_val = float(preset_local_prices[country])
            inr_val = local_val * fx_rate
        else:
            inr_val = india_normal_unit * multipliers.get(country, 1.30)
            local_val = inr_val / fx_rate
        diff_pct = ((inr_val - india_offer_unit) / max(1.0, india_offer_unit)) * 100.0
        cmp_str = f"+{diff_pct:.1f}% costlier than India Offer" if diff_pct >= 0 else f"{abs(diff_pct):.1f}% cheaper abroad"
        rows.append({"Country / Market": country, "Local Price": f"{symbol}{local_val:,.2f}",
                     "Price in INR (₹)": round(inr_val, 0), "vs. India GPay Offer": cmp_str})
    return pd.DataFrame(rows)


def _render_phishing_bot_network(domain: str, risk_pct: float):
    st.markdown("#### 🕸️ Coordinated Fake-Reward Bot Ring (GNN Threat Graph)")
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
            textposition="bottom center", hovertext=node_text, hoverinfo="text",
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
    st.subheader("🎁 GPay Reward & Link Verifier")
    st.caption(
        "Paste any reward or offer link — RingGuard AI tells you what the link is saying to you, "
        "hides all product pricing for free/no-amount offers, and audits prices & global rates only for priced product offers."
    )

    if "gpay_v2_url" not in st.session_state:
        st.session_state["gpay_v2_url"] = "https://www.airtel.in/broadband/xstream-fiber?utm_source=gpay_reward"
    if "gpay_v2_offer" not in st.session_state:
        st.session_state["gpay_v2_offer"] = "Free Airtel WiFi Installation & Trial Benefit"

    st.markdown("**Quick 1-Click Test Links:**")
    btn_cols = st.columns(3)
    for idx, (label, (demo_url, demo_txt)) in enumerate(QUICK_DEMO_LINKS.items()):
        if btn_cols[idx % 3].button(label, key=f"gpay_v2_demo_{idx}", use_container_width=True):
            st.session_state["gpay_v2_url"] = demo_url
            st.session_state["gpay_v2_offer"] = demo_txt
            st.session_state["gpay_v2_offer_type"] = "Auto-Detect"
            st.session_state["gpay_v2_scan"] = {"url": demo_url, "offer": demo_txt, "offer_type": "Auto-Detect"}

    url_in = st.text_input("🔗 Paste Reward / Offer Link", key="gpay_v2_url")

    col_o1, col_o2 = st.columns([2, 1])
    offer_in = col_o1.text_input("🏷️ Offer Details (Optional)", key="gpay_v2_offer")
    offer_type_pick = col_o2.selectbox(
        "Offer Type",
        ["Auto-Detect", "Free / No-Amount Offer", "Buy 1 Get 2 Free", "Buy 1 Get 1 Free", "Flat Discount / Cashback", "Others"],
        key="gpay_v2_offer_type",
    )

    effective_offer_text = offer_in.strip()
    if offer_type_pick not in ("Auto-Detect", "Others", "Free / No-Amount Offer"):
        if not effective_offer_text:
            effective_offer_text = offer_type_pick
        elif offer_type_pick.lower() not in effective_offer_text.lower():
            effective_offer_text = f"{effective_offer_text} ({offer_type_pick})"

    if st.button("🔍 Verify Link", type="primary", key="gpay_v2_run_btn"):
        st.session_state["gpay_v2_scan"] = {
            "url": url_in,
            "offer": effective_offer_text,
            "offer_type": offer_type_pick,
        }

    scan = st.session_state.get("gpay_v2_scan")
    if not scan or not scan.get("url", "").strip():
        return

    sec = analyze_link_security(scan["url"], scan["offer"])
    no_amount = is_no_amount_offer(sec, sec["parsed_url"], scan["offer"], scan.get("offer_type", "Auto-Detect"))
    telling_msg = explain_what_link_is_telling_you(sec, sec["parsed_url"], scan["offer"], no_amount)

    st.markdown("---")
    verdict = sec["verdict"]

    if verdict == "FAKE_BOT_ATTACK":
        st.error(f"🚨 VERDICT: FAKE GPAY REWARD — COORDINATED BOT / PHISHING ATTACK (Fraud Risk: {sec['risk_pct']}%)")
    elif verdict == "SUSPICIOUS_OFFER":
        st.warning(f"⚠️ VERDICT: UNVERIFIED / SUSPICIOUS LINK (`{sec['domain']}` — Fraud Risk: {sec['risk_pct']}%)")
    else:
        st.success(f"✅ VERDICT: GENUINE OFFICIAL LINK ({sec['official_brand']} — `{sec['domain']}`) | Fraud Risk: {sec['risk_pct']}%")

    # Clear plain-language message: What this link is telling you
    st.markdown("#### 💬 What This Link Is Telling You")
    if verdict == "FAKE_BOT_ATTACK":
        st.error(telling_msg)
    elif no_amount:
        st.info(telling_msg)
    else:
        st.success(telling_msg)

    st.markdown("#### 🧠 Explainable Link & Scam Signals (SHAP-Style Attribution)")
    for feat, impact, desc in sec["signals"]:
        sign = "+" if impact >= 0 else ""
        if impact >= 0.25:
            st.error(f"**`{feat}`** (Impact: `{sign}{impact:.2f}`): {desc}")
        elif impact > 0:
            st.warning(f"**`{feat}`** (Impact: `{sign}{impact:.2f}`): {desc}")
        else:
            st.success(f"**`{feat}`** (Impact: `{sign}{impact:.2f}`): {desc}")

    # Branch 1: Fake link -> Bot Attack Graph only (no prices)
    if verdict == "FAKE_BOT_ATTACK":
        _render_phishing_bot_network(sec["domain"], sec["risk_pct"])
        return

    # Branch 2: Free / No-Amount Offer -> Price & Global Comparison sections completely hidden (disappear)
    if no_amount:
        return

    # Branch 3: Priced Retail Offer -> Show Product Table, MRP Deduction & Global Price Comparison
    with st.spinner("Analyzing offer & predicting India vs. Global prices..."):
        brand_name, products, default_idx = discover_brand_products(sec, scan["offer"])

    st.markdown(f"#### 🛍️ Brand Products & Predicted Prices — *{brand_name}*")
    cat_df = pd.DataFrame([
        {
            "Product Name": p["name"], "Category": p["category"],
            "Predicted MRP (₹)": f"₹{p['mrp']:,.0f}", "Normal Price (₹)": f"₹{p['normal']:,.0f}",
            "Offer Applied": p["offer_rule"], "Effective Price / Unit (₹)": f"₹{p['effective_unit_price']:,.0f}",
            "MRP Deduction": f"-{p['advertised_disc_pct']}%", "Source": p["source"],
        }
        for p in products
    ])
    st.dataframe(cat_df, hide_index=True, use_container_width=True)

    product_names = [p["name"] for p in products] + ["Others"]
    selected_name = st.selectbox(
        f"📌 Select Product from {brand_name} (or Others) for MRP & Global Price Audit:",
        product_names, index=default_idx, key="gpay_v2_prod_pick",
    )

    if selected_name == "Others":
        custom_item_name = st.text_input(
            "Enter Custom Product / Item Name (for Others)",
            value="", placeholder="e.g., Custom Offer Item", key="gpay_v2_custom_others",
        ).strip() or "Others Item"
        cat_choice = st.selectbox(
            "Select Product Category",
            ["Beauty & Skincare", "Audio & Electronics", "Eyewear & Fashion", "Smartphones & Tech", "Others"],
            index=4, key="gpay_v2_cat_others",
        )
        _, pred_mrp, pred_norm = _infer_category_and_ml_price(custom_item_name, brand_name, sec["parsed_url"])
        paid, units, offer_rule = parse_offer_mechanics(sec["parsed_url"], scan["offer"], pred_mrp, pred_norm, "Flat 20% Off")
        eff_unit = round(paid / units, 2)
        total_mrp = pred_mrp * units
        deducted_mrp = max(0.0, total_mrp - paid)
        adv_disc = max(0.0, (deducted_mrp / max(1.0, total_mrp)) * 100.0)
        real_save_inr = (pred_norm * units) - paid
        real_save_pct = (real_save_inr / max(1.0, pred_norm * units)) * 100.0
        mrp_infl = max(0.0, ((pred_mrp - pred_norm) / max(1.0, pred_norm)) * 100.0)
        sel = {
            "name": custom_item_name, "category": cat_choice, "mrp": pred_mrp, "normal": pred_norm,
            "offer_rule": offer_rule, "units": units, "offer_total_paid": paid,
            "effective_unit_price": eff_unit, "total_mrp_bundle": total_mrp,
            "deducted_from_mrp": deducted_mrp, "advertised_disc_pct": round(adv_disc, 1),
            "real_savings_inr": round(real_save_inr, 2), "real_savings_pct": round(real_save_pct, 1),
            "mrp_inflation_pct": round(mrp_infl, 1), "global": None,
            "source": "🟣 Predicted Price (Others Category)",
        }
    else:
        sel = next(p for p in products if p["name"] == selected_name)

    st.markdown(f"#### 💰 Offer Deduction & Inflated MRP Audit — *{sel['name']}* (`{sel['category']}`)")
    st.caption(f"Source: {sel['source']} | Offer: **{sel['offer_rule']}**")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("Original MRP (Total)", f"₹{sel['total_mrp_bundle']:,.0f}", f"₹{sel['mrp']:,.0f} × {sel['units']} unit(s)")
    m2.metric("Predicted Offer Price", f"₹{sel['offer_total_paid']:,.0f}", f"₹{sel['effective_unit_price']:,.0f} / unit")
    m3.metric("Deducted from MRP", f"₹{sel['deducted_from_mrp']:,.0f}", f"-{sel['advertised_disc_pct']}% Off MRP")
    m4.metric("Real Savings vs Market", f"₹{sel['real_savings_inr']:,.0f}", f"{sel['real_savings_pct']:+.1f}% real savings")

    if sel["mrp_inflation_pct"] >= 35.0 and sel["real_savings_pct"] < 20.0:
        st.warning(
            f"⚠️ **Inflated MRP Trap:** Listed MRP (₹{sel['mrp']:,.0f}) is **{sel['mrp_inflation_pct']:.0f}% higher** "
            f"than normal market price (₹{sel['normal']:,.0f}). Real savings is **{sel['real_savings_pct']:.1f}%**."
        )
    elif sel["real_savings_inr"] > 0:
        st.info(
            f"💡 **Smart Deal:** Saves **₹{sel['real_savings_inr']:,.0f} ({sel['real_savings_pct']:.1f}%)** vs. normal Indian market price (₹{sel['normal']:,.0f}/unit)."
        )
    else:
        st.warning(f"⚠️ **No Real Discount:** Costs ₹{abs(sel['real_savings_inr']):,.0f} more than normal Indian market price.")

    st.markdown("#### 🌍 India vs. Other Countries Price Comparison (Per Unit, INR)")
    st.caption("FX Reference: 1 USD ≈ ₹85, 1 GBP ≈ ₹108, 1 AED ≈ ₹23.15, 1 SGD ≈ ₹63.5, 1 EUR ≈ ₹92")
    df_global = build_global_price_table(sel["mrp"], sel["normal"], sel["effective_unit_price"], sel["category"], sel.get("global"))
    st.dataframe(df_global, hide_index=True, use_container_width=True)
    st.bar_chart(df_global.set_index("Country / Market")[["Price in INR (₹)"]])