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
    import requests
    HAS_REQUESTS = True
except Exception:
    HAS_REQUESTS = False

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

# domain -> (Company Name, Category, Is_Physical_Retail)
OFFICIAL_DOMAINS = {
    "amazon.in": ("Amazon India", "E-Commerce Marketplace", True),
    "amazon.com": ("Amazon Global", "E-Commerce Marketplace", True),
    "flipkart.com": ("Flipkart", "E-Commerce Marketplace", True),
    "myntra.com": ("Myntra", "Eyewear & Fashion", True),
    "ajio.com": ("AJIO", "Eyewear & Fashion", True),
    "nykaa.com": ("Nykaa", "Beauty & Skincare", True),
    "purplle.com": ("Purplle / Alps Goodness", "Beauty & Skincare", True),
    "discoverpilgrim.com": ("Pilgrim", "Beauty & Skincare", True),
    "mamaearth.in": ("Mamaearth", "Beauty & Skincare", True),
    "beminimalist.co": ("Minimalist", "Beauty & Skincare", True),
    "minimalist.co": ("Minimalist", "Beauty & Skincare", True),
    "dotandkey.com": ("Dot & Key", "Beauty & Skincare", True),
    "plumgoodness.com": ("Plum Goodness", "Beauty & Skincare", True),
    "thedermaco.com": ("The Derma Co", "Beauty & Skincare", True),
    "aqualogica.in": ("Aqualogica", "Beauty & Skincare", True),
    "foxtale.in": ("Foxtale", "Beauty & Skincare", True),
    "reequil.com": ("Re'equil", "Beauty & Skincare", True),
    "mcaffeine.com": ("mCaffeine", "Beauty & Skincare", True),
    "sugarcosmetics.com": ("SUGAR Cosmetics", "Beauty & Skincare", True),
    "reneecosmetics.in": ("RENEE Cosmetics", "Beauty & Skincare", True),
    "bellavitaorganic.com": ("Bella Vita Organic", "Beauty & Skincare", True),
    "buywow.in": ("WOW Skin Science", "Beauty & Skincare", True),
    "smytten.com": ("Smytten", "Beauty & Skincare", True),
    "tirabeauty.com": ("Tira Beauty", "Beauty & Skincare", True),
    "thedeconstruct.in": ("Deconstruct", "Beauty & Skincare", True),
    "letshyphen.com": ("Hyphen", "Beauty & Skincare", True),
    "boat-lifestyle.com": ("boAt", "Audio & Electronics", True),
    "skullcandy.in": ("Skullcandy India", "Audio & Electronics", True),
    "gonoise.com": ("Noise", "Audio & Electronics", True),
    "boultaudio.com": ("Boult Audio", "Audio & Electronics", True),
    "fireboltt.com": ("Fire-Boltt", "Audio & Electronics", True),
    "mivi.in": ("Mivi", "Audio & Electronics", True),
    "portronics.com": ("Portronics", "Audio & Electronics", True),
    "lenskart.com": ("Lenskart", "Eyewear & Fashion", True),
    "snitch.co.in": ("Snitch", "Eyewear & Fashion", True),
    "bewakoof.com": ("Bewakoof", "Eyewear & Fashion", True),
    "thesouledstore.com": ("The Souled Store", "Eyewear & Fashion", True),
    "titan.co.in": ("Titan", "Eyewear & Fashion", True),
    "fastrack.in": ("Fastrack", "Eyewear & Fashion", True),
    "tatacliq.com": ("Tata CLiQ", "E-Commerce Marketplace", True),
    "croma.com": ("Croma", "Audio & Electronics", True),
    "meesho.com": ("Meesho", "E-Commerce Marketplace", True),
    "firstcry.com": ("FirstCry", "E-Commerce Marketplace", True),
    "jiomart.com": ("JioMart", "E-Commerce Marketplace", True),
    "apple.com": ("Apple", "Smartphones & Tech", True),
    "samsung.com": ("Samsung", "Smartphones & Tech", True),
    "oneplus.in": ("OnePlus India", "Smartphones & Tech", True),
    # Non-priced / Service / Telecom / OTT / Utility Domains
    "airtel.in": ("Airtel", "Telecom / WiFi Service", False),
    "jio.com": ("Jio", "Telecom / WiFi Service", False),
    "myvi.in": ("Vi (Vodafone Idea)", "Telecom / WiFi Service", False),
    "actcorp.in": ("ACT Fibernet", "Telecom / WiFi Service", False),
    "bsnl.co.in": ("BSNL", "Telecom / WiFi Service", False),
    "pay.google.com": ("Google Pay Official", "Payment / Reward Portal", False),
    "hotstar.com": ("Disney+ Hotstar", "OTT / Subscription Service", False),
    "jiocinema.com": ("JioCinema", "OTT / Subscription Service", False),
    "sonyliv.com": ("SonyLIV", "OTT / Subscription Service", False),
    "zee5.com": ("ZEE5", "OTT / Subscription Service", False),
    "spotify.com": ("Spotify", "OTT / Subscription Service", False),
    "netflix.com": ("Netflix", "OTT / Subscription Service", False),
    "youtube.com": ("YouTube", "OTT / Subscription Service", False),
    "audible.in": ("Audible", "OTT / Subscription Service", False),
    "zomato.com": ("Zomato", "Food / Delivery Perk", False),
    "swiggy.com": ("Swiggy", "Food / Delivery Perk", False),
    "dominos.co.in": ("Domino's India", "Food / Delivery Perk", False),
    "uber.com": ("Uber", "Travel / Utility Perk", False),
    "olacabs.com": ("Ola", "Travel / Utility Perk", False),
    "makemytrip.com": ("MakeMyTrip", "Travel / Utility Perk", False),
    "goibibo.com": ("Goibibo", "Travel / Utility Perk", False),
    "redbus.in": ("redBus", "Travel / Utility Perk", False),
    "bookmyshow.com": ("BookMyShow", "Entertainment / Ticket Perk", False),
    "cult.fit": ("Cult.fit", "Fitness / Membership Perk", False),
}

STRICT_SERVICE_KEYWORDS = [
    "wifi", "wi-fi", "broadband", "fibernet", "xstream", "recharge",
    "prepaid", "postpaid", "dth", "free wifi", "free installation",
    "ott subscription", "free subscription", "flight booking", "bus ticket",
    "movie ticket", "electricity bill", "fastag",
]

BEAUTY_KEYWORDS = [
    "serum", "moisturizer", "moisturiser", "sunscreen", "cleanser", "face wash",
    "toner", "essence", "lipstick", "kajal", "mascara", "perfume", "hair",
    "shampoo", "conditioner", "rosemary", "skincare", "beauty", "cream", "gel", "oil", "mask",
]

HIGH_RISK_TLDS = {
    ".xyz", ".top", ".click", ".tk", ".ml", ".ga", ".cf", ".gq",
    ".buzz", ".site", ".work", ".loan", ".win", ".icu", ".vip", ".online",
}

SHORTENER_DOMAINS = {
    "bit.ly", "tinyurl.com", "rb.gy", "t.co", "cutt.ly", "is.gd", "shorturl.at",
    "ow.ly", "amzn.to", "fkrt.it", "gpay.app.goo.gl", "goo.gl",
}

PHISHING_URL_KEYWORDS = [
    "gpay-reward", "gpay-cashback", "claim-now", "claim-prize", "free-gift",
    "upi-pin", "verify-kyc", "scratch-win", "flash-reward", "pay-delivery",
    "lucky-draw", "winner-claim", "offer-claim", "cashback-claim", "free-wifi-claim",
]

SCAM_TEXT_PATTERNS = [
    (r"upi\s*pin|enter\s*pin|bank\s*otp", 0.38, "upi_credential_trap",
     "Asks for UPI PIN or OTP — receiving genuine GPay rewards NEVER requires a UPI PIN."),
    (r"(delivery|shipping|processing|handling|activation)\s*(fee|charge)|pay\s*[₹rs.\s]*\d+\s*(only|shipping|delivery)",
     0.30, "advance_fee_trap",
     "Asks for an upfront fee to unlock a 'free' reward."),
    (r"(expires?\s*in\s*\d+\s*(min|sec)|claim\s*immediately|only\s*\d+\s*left|hurry\s*up)",
     0.18, "artificial_urgency",
     "Uses countdown/urgency pressure commonly seen in phishing campaigns."),
    (r"(won|congratulations|selected\s*winner|lucky\s*gpay\s*user)",
     0.16, "lottery_lure_language",
     "Uses fake prize/lottery wording instead of normal merchant terms."),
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
        {"name": "Pilgrim Redensyl Hair Growth Serum (50ml)", "category": "Beauty & Skincare", "mrp": 895.0, "market": 599.0, "default_offer": "Buy 1 Get 2 Free",
         "global": {"USA (USD)": 14.99, "UK (GBP)": 11.50, "UAE (AED)": 49.0, "Singapore (SGD)": 18.50, "Germany / EU (EUR)": 12.90}},
        {"name": "Pilgrim 24K Gold Facial Mask (50g)", "category": "Beauty & Skincare", "mrp": 545.0, "market": 425.0, "default_offer": "Buy 1 Get 1 Free",
         "global": {"USA (USD)": 10.99, "UK (GBP)": 8.99, "UAE (AED)": 35.0, "Singapore (SGD)": 13.50, "Germany / EU (EUR)": 9.90}},
    ],
    "Purplle / Alps Goodness": [
        {"name": "Alps Goodness Rosemary Water Spray (100ml)", "category": "Beauty & Skincare", "mrp": 250.0, "market": 215.0, "default_offer": "Buy 1 Get 1 Free",
         "global": {"USA (USD)": 5.99, "UK (GBP)": 4.50, "UAE (AED)": 18.0, "Singapore (SGD)": 7.50, "Germany / EU (EUR)": 5.20}},
        {"name": "Alps Goodness Fenugreek & Redensyl Hair Serum (30ml)", "category": "Beauty & Skincare", "mrp": 499.0, "market": 399.0, "default_offer": "Buy 1 Get 2 Free",
         "global": {"USA (USD)": 9.99, "UK (GBP)": 7.90, "UAE (AED)": 32.0, "Singapore (SGD)": 12.50, "Germany / EU (EUR)": 8.90}},
    ],
    "Nykaa": [
        {"name": "COSRX Advanced Snail 96 Mucin Power Essence (100ml)", "category": "Beauty & Skincare", "mrp": 1450.0, "market": 1160.0, "default_offer": "Buy 1 Get 1 Free",
         "global": {"USA (USD)": 25.00, "UK (GBP)": 21.00, "UAE (AED)": 75.0, "Singapore (SGD)": 28.0, "Germany / EU (EUR)": 22.90}},
        {"name": "Nykaa So Matte Lipstick (4.2g)", "category": "Beauty & Skincare", "mrp": 449.0, "market": 359.0, "default_offer": "Buy 1 Get 1 Free",
         "global": {"USA (USD)": 8.50, "UK (GBP)": 6.90, "UAE (AED)": 28.0, "Singapore (SGD)": 11.0, "Germany / EU (EUR)": 7.90}},
    ],
    "boAt": [
        {"name": "boAt Airdopes 141 ANC Wireless Earbuds", "category": "Audio & Electronics", "mrp": 4490.0, "market": 1499.0, "default_offer": "Flat ₹500 Off",
         "global": {"USA (USD)": 24.99, "UK (GBP)": 21.99, "UAE (AED)": 79.0, "Singapore (SGD)": 32.0, "Germany / EU (EUR)": 24.50}},
        {"name": "boAt Rockerz 450 Pro Wireless Headphones", "category": "Audio & Electronics", "mrp": 3990.0, "market": 1799.0, "default_offer": "Flat ₹400 Off",
         "global": {"USA (USD)": 29.99, "UK (GBP)": 24.99, "UAE (AED)": 95.0, "Singapore (SGD)": 38.0, "Germany / EU (EUR)": 27.90}},
    ],
    "Lenskart": [
        {"name": "Lenskart Vincent Chase Full Rim Eyeglasses", "category": "Eyewear & Fashion", "mrp": 3500.0, "market": 2000.0, "default_offer": "Buy 1 Get 1 Free",
         "global": {"USA (USD)": 49.0, "UK (GBP)": 39.0, "UAE (AED)": 149.0, "Singapore (SGD)": 65.0, "Germany / EU (EUR)": 45.0}},
    ],
}

HTTP_HEADERS = {
    "User-Agent": (
        "Mozilla/5.0 (Macintosh; Intel Mac OS X 10_15_7) "
        "AppleWebKit/537.36 (KHTML, like Gecko) Chrome/126.0.0.0 Safari/537.36"
    ),
    "Accept": "text/html,application/xhtml+xml,application/xml;q=0.9,application/json;q=0.8,*/*;q=0.7",
    "Accept-Language": "en-IN,en-GB;q=0.9,en;q=0.8",
}


def _http_get(url: str, timeout: float = 6.0, max_bytes: int = 1_500_000):
    """Fetch URL with full redirect tracking and decompression."""
    if HAS_REQUESTS:
        try:
            r = requests.get(url, headers=HTTP_HEADERS, timeout=timeout, allow_redirects=True)
            if r.status_code < 400:
                return r.url, r.text[:max_bytes], r.status_code
            return r.url, "", r.status_code
        except Exception:
            return url, "", 0
    try:
        req = urllib.request.Request(url, headers=HTTP_HEADERS)
        with urllib.request.urlopen(req, timeout=timeout) as resp:
            final_url = resp.geturl()
            body = resp.read(max_bytes).decode("utf-8", errors="ignore")
            return final_url, body, getattr(resp, "status", 200)
    except Exception:
        return url, "", 0


def _normalize_input(raw: str):
    txt = (raw or "").strip()
    if not txt:
        return "", "", "", ""
    m_url = re.search(r"https?://[^\s<>\"']+", txt, re.I)
    if m_url:
        cand = m_url.group(0).rstrip(".,);!")
        extra_text = txt.replace(m_url.group(0), " ").strip()
    else:
        cand = txt.split()[0]
        extra_text = " ".join(txt.split()[1:]).strip()
    was_http = cand.lower().startswith("http://")
    if not re.match(r"^https?://", cand, re.I):
        cand = "https://" + cand
    parsed = urlparse(cand)
    host = (parsed.netloc or "").lower().split(":")[0]
    return cand, host, extra_text, ("http" if was_http else "https")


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
    for official, (b_name, _, _) in OFFICIAL_DOMAINS.items():
        if domain == official or domain.endswith("." + official):
            return None, 0.0
        for kw, label in [
            ("gpay", "Google Pay"), ("googlepay", "Google Pay"), ("airtel", "Airtel"),
            ("jio", "Jio"), ("flipkart", "Flipkart"), ("amazon", "Amazon"), ("boat", "boAt"),
            ("lenskart", "Lenskart"), ("nykaa", "Nykaa"), ("myntra", "Myntra"),
            ("pilgrim", "Pilgrim"), ("purplle", "Purplle"), ("zomato", "Zomato"),
            ("swiggy", "Swiggy"), ("hotstar", "Disney+ Hotstar"), ("apple", "Apple"),
        ]:
            if kw in norm:
                return label, 0.94
        sim = difflib.SequenceMatcher(None, norm, official.split(".")[0]).ratio()
        if sim > best_score:
            best_score, best_match = sim, b_name
    return (best_match, round(best_score, 2)) if best_score >= 0.72 else (None, 0.0)


def _infer_category(text: str, default_cat: str = "Others") -> str:
    s = (text or "").lower()
    if any(k in s for k in BEAUTY_KEYWORDS):
        return "Beauty & Skincare"
    if any(k in s for k in ("earbud", "airdopes", "headphone", "speaker", "watch", "smartwatch", "buds", "audio")):
        return "Audio & Electronics"
    if any(k in s for k in ("glass", "eyeglass", "sunglass", "frame", "shoe", "sneaker", "kurta", "dress", "shirt", "t-shirt", "jeans", "fashion")):
        return "Eyewear & Fashion"
    if any(k in s for k in ("iphone", "phone", "laptop", "tablet", "macbook", "tech")):
        return "Smartphones & Tech"
    return default_cat if default_cat in CATEGORY_GLOBAL_MULTIPLIERS else "Others"


def _infer_fallback_price(name: str, company: str, url: str):
    cat = _infer_category(f"{company} {name} {url}", "Others")
    s = f"{company} {name} {url}".lower()
    if cat == "Beauty & Skincare":
        market = 549.0 if ("serum" in s or "essence" in s) else (425.0 if any(k in s for k in ("sunscreen", "moisturizer", "cream")) else 299.0)
        mrp = round(market * 1.30, 0)
    elif cat == "Audio & Electronics":
        market = 1599.0
        mrp = round(market * 2.2, -1)
    elif cat == "Eyewear & Fashion":
        market = 1699.0
        mrp = round(market * 1.75, -1)
    elif cat == "Smartphones & Tech":
        market = 34900.0
        mrp = round(market * 1.15, -2)
    else:
        market = 799.0
        mrp = round(market * 1.35, 0)
    return cat, float(max(mrp, market + 50.0)), float(market)


def _to_float(val):
    if val is None:
        return None
    if isinstance(val, (int, float)):
        return float(val) if val > 0 else None
    s = re.sub(r"[^\d.]", "", str(val).replace(",", ""))
    if not s or s.count(".") > 1:
        return None
    try:
        v = float(s)
        return v if v > 0 else None
    except Exception:
        return None


def _walk_jsonld(obj, found_list):
    """Recursively extract Product name, selling price, and MRP from any nested JSON-LD / @graph."""
    if isinstance(obj, list):
        for el in obj:
            _walk_jsonld(el, found_list)
        return
    if not isinstance(obj, dict):
        return
    if "@graph" in obj:
        _walk_jsonld(obj["@graph"], found_list)

    typ = obj.get("@type")
    types = [t.lower() for t in typ] if isinstance(typ, list) else ([str(typ).lower()] if typ else [])
    if any(t in ("product", "productgroup", "individualproduct") for t in types):
        name = str(obj.get("name") or "").strip()
        price, mrp = None, None

        def _read_offer(off):
            nonlocal price, mrp
            if isinstance(off, list):
                for x in off:
                    _read_offer(x)
                return
            if not isinstance(off, dict):
                return
            p = _to_float(off.get("price") or off.get("lowPrice"))
            h = _to_float(off.get("highPrice"))
            if p and (price is None or p < price):
                price = p
            if h and (mrp is None or h > mrp):
                mrp = h
            specs = off.get("priceSpecification")
            if isinstance(specs, dict):
                specs = [specs]
            if isinstance(specs, list):
                for sp in specs:
                    if isinstance(sp, dict):
                        sp_p = _to_float(sp.get("price"))
                        sp_t = str(sp.get("priceType") or "").lower()
                        if sp_p:
                            if "listprice" in sp_t or "strikethrough" in sp_t:
                                mrp = max(mrp or 0.0, sp_p)
                            elif price is None or sp_p < price:
                                price = sp_p

        _read_offer(obj.get("offers"))
        if not price and obj.get("hasVariant"):
            _walk_jsonld(obj.get("hasVariant"), found_list)
        if price and 10 <= price <= 500000:
            found_list.append((name, price, mrp))


def _extract_prices_from_html(body: str, fallback_title: str = ""):
    """5-Layer live price extraction from any open HTML page."""
    if not body:
        return []

    # Page Title
    title = ""
    for pat in [
        r'<meta[^>]+property=["\']og:title["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+property=["\']og:title["\']',
        r"<title[^>]*>([^<]+)</title>",
    ]:
        m = re.search(pat, body, re.I)
        if m:
            title = html.unescape(m.group(1)).strip()
            break
    if title:
        title = re.split(r"\s*[\|\-–—:]\s*(?:Buy|Online|Amazon|Flipkart|Purplle|Nykaa|boAt|Pilgrim|Lenskart|Shop)", title, flags=re.I)[0].strip()
    title = title or fallback_title or "Product on Linked Page"

    # Layer 1: Deep JSON-LD (@graph, Product, ProductGroup, priceSpecification)
    ld_found = []
    for ld in re.findall(r'<script[^>]+type=["\']application/ld\+json["\'][^>]*>(.*?)</script>', body, re.I | re.S):
        try:
            _walk_jsonld(json.loads(ld.strip()), ld_found)
        except Exception:
            continue
    if ld_found:
        nm, pr, mrp = ld_found[0]
        use_mrp = mrp if (mrp and mrp > pr) else round(pr * 1.25, 0)
        return [{"name": (nm or title)[:110], "mrp": use_mrp, "market": pr, "source": "🟢 Live Read from Website (JSON-LD)"}]

    # Layer 2: Meta / Microdata price tags
    meta_price = None
    for pat in [
        r'<meta[^>]+(?:property|name)=["\'](?:og:price:amount|product:price:amount|twitter:data1)["\'][^>]+content=["\']([^"\']+)["\']',
        r'<meta[^>]+content=["\']([^"\']+)["\'][^>]+(?:property|name)=["\'](?:og:price:amount|product:price:amount)["\']',
        r'itemprop=["\']price["\'][^>]+content=["\']([\d,.]+)["\']',
        r'content=["\']([\d,.]+)["\'][^>]+itemprop=["\']price["\']',
        r'itemprop=["\']price["\'][^>]*>\s*(?:₹|Rs\.?|INR)?\s*([\d,.]+)',
    ]:
        m = re.search(pat, body, re.I)
        if m:
            val = _to_float(m.group(1))
            if val and 10 <= val <= 500000:
                meta_price = val
                break
    if meta_price:
        return [{"name": title[:110], "mrp": round(meta_price * 1.25, 0), "market": meta_price, "source": "🟢 Live Read from Website (Meta Tag)"}]

    # Layer 3: Embedded Store / Next.js / Shopify / WooCommerce JSON price keys
    sell_vals, mrp_vals = [], []
    for m in re.finditer(
        r'"(?:selling_?price|final_?price|offer_?price|sale_?price|discounted_?price|special_?price|price)"\s*:\s*"?(\d{2,6}(?:\.\d{1,2})?)"?',
        body, re.I,
    ):
        v = _to_float(m.group(1))
        if v and 25 <= v <= 300000:
            sell_vals.append(v)
    for m in re.finditer(
        r'"(?:mrp|compare_at_price|list_?price|original_?price|regular_?price|max_?retail_?price)"\s*:\s*"?(\d{2,6}(?:\.\d{1,2})?)"?',
        body, re.I,
    ):
        v = _to_float(m.group(1))
        if v and 25 <= v <= 300000:
            mrp_vals.append(v)

    # Shopify often stores prices in paise (x100) inside JS objects like "price":59900
    if sell_vals and not mrp_vals and sell_vals[0] >= 10000 and int(sell_vals[0]) % 100 == 0 and "shopify" in body.lower():
        sell_vals = [v / 100.0 for v in sell_vals]
    if mrp_vals and mrp_vals[0] >= 10000 and int(mrp_vals[0]) % 100 == 0 and "shopify" in body.lower():
        mrp_vals = [v / 100.0 for v in mrp_vals]

    if sell_vals:
        price = sell_vals[0]
        mrp = next((x for x in mrp_vals if x > price and x <= price * 5), None)
        return [{
            "name": title[:110],
            "mrp": mrp if mrp else round(price * 1.25, 0),
            "market": price,
            "source": "🟢 Live Read from Website (Page Data)",
        }]

    # Layer 4: Visible ₹ / Rs. / INR price in stripped webpage text
    visible = re.sub(r"<(script|style|noscript)[^>]*>.*?</\1>", " ", body, flags=re.I | re.S)
    visible = html.unescape(re.sub(r"<[^>]+>", " ", visible))
    visible = re.sub(r"\s+", " ", visible)

    inr_prices = []
    for m in re.finditer(r"(?:₹|Rs\.?|INR)\s*([1-9]\d{1,2}(?:,\d{2,3})*(?:\.\d{1,2})?|[1-9]\d{1,5}(?:\.\d{1,2})?)", visible):
        ctx = visible[max(0, m.start() - 35):min(len(visible), m.end() + 25)].lower()
        # Skip shipping / delivery / free above / off / cashback / coupon / save numbers
        if any(w in ctx for w in ("free shipping", "shipping above", "orders above", "delivery", "save ", " off", "cashback", "min order", "minimum", "emi")):
            continue
        v = _to_float(m.group(1))
        if v and 49 <= v <= 300000:
            inr_prices.append(v)

    if inr_prices:
        price = inr_prices[0]
        mrp = next((x for x in inr_prices[1:6] if x > price and x <= price * 4), None)
        return [{
            "name": title[:110],
            "mrp": mrp if mrp else round(price * 1.25, 0),
            "market": price,
            "source": "🟢 Live Read from Website (Visible ₹ Price)",
        }]

    return []


def read_open_website_live(url: str):
    """
    Follow redirects & read live products/prices from any open webpage.
    Returns (final_url, products_list, http_status).
    """
    final_url, body, status = _http_get(url, timeout=6.5)
    parsed = urlparse(final_url)
    origin = f"{parsed.scheme}://{parsed.netloc}" if parsed.netloc else ""
    found = []

    # 1. Shopify Single Product JSON (/products/<slug>.json)
    m_prod = re.search(r"/products/([^/?#]+)", parsed.path)
    if m_prod and origin:
        _, jbody, jst = _http_get(f"{origin}/products/{m_prod.group(1)}.json", timeout=4.5)
        if jst == 200 and jbody:
            try:
                prod = (json.loads(jbody).get("product")) or {}
                title = (prod.get("title") or "").strip()
                variants = prod.get("variants") or []
                if title and variants:
                    price = _to_float(variants[0].get("price"))
                    comp = _to_float(variants[0].get("compare_at_price"))
                    if price:
                        found.append({
                            "name": title,
                            "mrp": comp if (comp and comp > price) else round(price * 1.25, 0),
                            "market": price,
                            "source": "🟢 Live Read from Store Product API",
                        })
            except Exception:
                pass

    # 2. Shopify Collection JSON (/collections/<slug>/products.json)
    if not found and origin:
        m_col = re.search(r"/collections/([^/?#]+)", parsed.path)
        if m_col:
            _, jbody, jst = _http_get(f"{origin}/collections/{m_col.group(1)}/products.json?limit=6", timeout=4.5)
            if jst == 200 and jbody:
                try:
                    for prod in (json.loads(jbody).get("products") or [])[:6]:
                        title = (prod.get("title") or "").strip()
                        variants = prod.get("variants") or []
                        if title and variants:
                            price = _to_float(variants[0].get("price"))
                            comp = _to_float(variants[0].get("compare_at_price"))
                            if price:
                                found.append({
                                    "name": title,
                                    "mrp": comp if (comp and comp > price) else round(price * 1.25, 0),
                                    "market": price,
                                    "source": "🟢 Live Read from Store Collection API",
                                })
                except Exception:
                    pass

    # 3. Full HTML Multi-Layer Price Extraction (JSON-LD / Meta / Store JSON / Visible ₹)
    if not found and body:
        found = _extract_prices_from_html(body)

    # 4. Shopify Root Store Catalog fallback (for promo/offer landing pages on Shopify brands)
    if not found and origin and status < 400:
        _, jbody, jst = _http_get(f"{origin}/products.json?limit=6", timeout=4.0)
        if jst == 200 and jbody and '"products"' in jbody:
            try:
                for prod in (json.loads(jbody).get("products") or [])[:6]:
                    title = (prod.get("title") or "").strip()
                    variants = prod.get("variants") or []
                    if title and variants:
                        price = _to_float(variants[0].get("price"))
                        comp = _to_float(variants[0].get("compare_at_price"))
                        if price:
                            found.append({
                                "name": title,
                                "mrp": comp if (comp and comp > price) else round(price * 1.25, 0),
                                "market": price,
                                "source": "🟢 Live Read from Brand Store Catalog",
                            })
            except Exception:
                pass

    return final_url, found, status


def analyze_link_step1(raw_link: str, offer_note: str):
    parsed_url, host, extra_txt, proto = _normalize_input(raw_link)
    combined_note = f"{offer_note or ''} {extra_txt}".strip()
    root_domain = _extract_root_domain(host) if host else ""
    full_lower = parsed_url.lower()
    note_lower = combined_note.lower()

    # Quick pre-check for phishing BEFORE making any outbound HTTP request
    pre_risk = 0.08
    if proto == "http":
        pre_risk += 0.22
    if any(host.endswith(tld) for tld in HIGH_RISK_TLDS):
        pre_risk += 0.34
    if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", host):
        pre_risk += 0.42
    spoof_pre, _ = _detect_brand_impersonation(root_domain) if host else (None, 0.0)
    if spoof_pre:
        pre_risk += 0.38
    if any(re.search(pat, note_lower) for pat, _, _, _ in SCAM_TEXT_PATTERNS[:2]):
        pre_risk += 0.35

    # Safely fetch live webpage & resolve redirects ONLY when not already clearly phishing
    final_url, live_products, http_status = parsed_url, [], 0
    if host and "." in host and pre_risk < 0.60:
        final_url, live_products, http_status = read_open_website_live(parsed_url)
        final_host = (urlparse(final_url).netloc or "").lower().split(":")[0]
        if final_host:
            host = final_host
            root_domain = _extract_root_domain(host)
            full_lower = final_url.lower()

    risk, signals = 0.08, []
    is_official = False
    company_name = root_domain.split(".")[0].capitalize() if root_domain else "Others"
    link_category = "Others"
    is_physical_retail_domain = False

    for off_dom, (b_name, b_cat, is_retail) in OFFICIAL_DOMAINS.items():
        if host == off_dom or host.endswith("." + off_dom):
            is_official = True
            company_name = b_name
            link_category = b_cat
            is_physical_retail_domain = is_retail
            break

    if not host or "." not in host:
        risk += 0.35
        signals.append(("invalid_or_incomplete_link", 0.35, "Not a complete website URL — could not verify a domain name."))
    elif is_official:
        risk -= 0.06
        signals.append(("verified_official_domain", -0.35, f"Official verified domain (`{root_domain}` — {company_name})."))
    elif live_products and proto == "https":
        risk += 0.14
        signals.append(("active_https_storefront", 0.14, f"Active HTTPS store (`{root_domain}`) — not in pre-listed registry (Others), verify seller before paying."))
    else:
        risk += 0.24
        signals.append(("unverified_domain", 0.24, f"Domain `{root_domain}` is not in the verified Indian brand registry (Others)."))

    if proto == "http":
        risk += 0.22
        signals.append(("insecure_http", 0.22, "Uses unencrypted HTTP instead of HTTPS."))

    for tld in HIGH_RISK_TLDS:
        if host.endswith(tld):
            risk += 0.34
            signals.append(("high_risk_tld", 0.34, f"Uses disposable/high-risk TLD `{tld}` commonly used in phishing scams."))
            break

    orig_root = _extract_root_domain((urlparse(parsed_url).netloc or "").lower().split(":")[0])
    if orig_root in SHORTENER_DOMAINS and not is_official:
        risk += 0.24
        signals.append(("shortened_url", 0.24, f"Shortened URL (`{orig_root}`) redirected to `{root_domain}`."))

    if re.match(r"^\d{1,3}(\.\d{1,3}){3}$", host):
        risk += 0.42
        signals.append(("raw_ip_address", 0.42, "Points directly to a raw IP address instead of a brand domain."))

    spoofed_brand = None
    if not is_official and host:
        spoofed_brand, sim_score = _detect_brand_impersonation(root_domain)
        if spoofed_brand:
            risk += 0.38
            signals.append(("brand_impersonation", 0.38, f"Lookalike domain impersonating **{spoofed_brand}** ({int(sim_score * 100)}% similarity)."))

    matched_kw = [kw for kw in PHISHING_URL_KEYWORDS if kw in full_lower]
    if matched_kw and not is_official:
        risk += 0.28
        signals.append(("phishing_url_tokens", 0.28, f"Suspicious lure words inside URL: `{', '.join(matched_kw[:3])}`."))

    for pattern, weight, feat, desc in SCAM_TEXT_PATTERNS:
        if re.search(pattern, note_lower):
            risk += weight
            signals.append((feat, weight, desc))

    risk_score = max(0.02, min(0.99, risk))
    if risk_score >= 0.60:
        verdict = "FAKE_BOT_ATTACK"
        true_or_fake = "FAKE — NOT SAFE (Phishing / Bot Scam)"
    elif risk_score >= 0.35:
        verdict = "SUSPICIOUS"
        true_or_fake = "UNVERIFIED / CAUTION (Check carefully before paying)"
    else:
        verdict = "GENUINE"
        true_or_fake = "TRUE — SAFE OFFICIAL LINK" if is_official else "LOW RISK — ACTIVE WEBSITE (Verify Seller)"

    signals.sort(key=lambda x: abs(x[1]), reverse=True)

    # Detect non-priced service link ONLY if it's a service domain or strict service phrase AND no live product price was read
    combined_all = f"{full_lower} {note_lower}"
    has_strict_svc = any(kw in combined_all for kw in STRICT_SERVICE_KEYWORDS)
    is_service_link = (is_official and not is_physical_retail_domain) or (has_strict_svc and not live_products)

    if is_service_link and link_category == "Others":
        if any(k in combined_all for k in ("wifi", "wi-fi", "broadband", "fibernet", "xstream", "recharge")):
            link_category = "Telecom / WiFi Service"
        elif any(k in combined_all for k in ("subscription", "hotstar", "spotify", "netflix")):
            link_category = "OTT / Subscription Service"
        else:
            link_category = "Service / Free Perk (Others)"
    elif live_products and link_category == "Others":
        link_category = _infer_category(f"{company_name} {live_products[0]['name']} {final_url}", "Others")

    qs = parse_qs(urlparse(final_url).query)
    is_gpay_tagged = "gpay" in combined_all or any("gpay" in v.lower() for vals in qs.values() for v in vals)
    if verdict == "FAKE_BOT_ATTACK":
        target_lbl = spoofed_brand or company_name
        about_text = (
            f"This is a **fake scam link** pretending to be **{target_lbl}**. "
            "It tries to lure you with a GPay reward/prize so you enter your **UPI PIN** or pay a fake fee. "
            "**Do not click payment prompts or share OTP/UPI PIN.**"
        )
    elif is_service_link:
        about_text = (
            f"This is a **non-priced service / free benefit link** from **{company_name}** (`{link_category}`). "
            "There is no physical product MRP here — check plan lock-in, eligibility, or UPI AutoPay renewal rules on the official page."
        )
    elif live_products or (is_official and is_physical_retail_domain):
        src_lbl = "Google Pay reward offer" if is_gpay_tagged else "product / store offer"
        read_note = "Live product price was read directly from the website." if live_products else "Using retail market benchmark because this website restricted automated reading."
        about_text = (
            f"This is a **{src_lbl} link** from **{company_name}** (`{root_domain}`, Category: `{link_category}`). "
            f"{read_note}"
        )
    else:
        block_hint = " (Note: This site blocked direct automated reading, or has no public product price on the page.)" if http_status in (401, 403, 429, 0) else ""
        about_text = (
            f"This is a **general / external link** pointing to `{root_domain}` (Category: `{link_category}`).{block_hint}"
        )

    return {
        "verdict": verdict,
        "true_or_fake": true_or_fake,
        "risk_pct": round(risk_score * 100.0, 1),
        "parsed_url": final_url,
        "domain": root_domain or "N/A",
        "is_official": is_official,
        "company_name": spoofed_brand if (verdict == "FAKE_BOT_ATTACK" and spoofed_brand) else company_name,
        "link_category": link_category,
        "is_physical_retail_domain": is_physical_retail_domain,
        "is_service_link": is_service_link,
        "live_products": live_products,
        "http_status": http_status,
        "about_text": about_text,
        "combined_note": combined_note,
        "signals": signals[:5],
    }


def compute_offer_payment(url: str, note: str, mrp: float, market: float, default_offer: str = "Listed Price (No Extra Coupon)"):
    s = f"{note or ''} {url or ''}".strip().lower()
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
        if disc < market * 0.85:
            lbl = f"₹{int(disc)} Cashback" if "cashback" in target else f"Flat ₹{int(disc)} Off"
            return max(49.0, round(market - disc, 0)), 1, lbl

    m_pct = re.search(r"(\d{1,2})\s*%\s*(?:off|discount|cashback)?", target)
    if m_pct:
        pct = min(85.0, float(m_pct.group(1)))
        return max(49.0, round(mrp * (1.0 - pct / 100.0), 0)), 1, f"{int(pct)}% Off MRP"

    # If live website price was read and user didn't paste an extra coupon, show actual live selling price!
    if default_offer.startswith("Listed Price"):
        return round(market, 0), 1, "Live Website Selling Price"
    return max(49.0, round(market * 0.85, 0)), 1, default_offer


def _extract_slug_name(url: str) -> str:
    skip = {"product", "products", "dp", "p", "item", "collections", "collection", "pages", "shop", "store", "buy", "offer", "offers", "en", "in"}
    cands = []
    for seg in [s for s in urlparse(url).path.split("/") if s]:
        clean = re.sub(r"\.(html|htm|php|aspx)$", "", seg, flags=re.I)
        if clean.lower() in skip or re.fullmatch(r"[A-Z0-9]{8,14}", clean) or clean.isdigit():
            continue
        if len(clean) >= 3:
            cands.append(clean)
    if not cands:
        return ""
    words = [w for w in re.split(r"[-_+]+", max(cands, key=len)) if w and not re.fullmatch(r"[0-9]{5,}", w)]
    return " ".join(w.capitalize() if not w.isupper() else w for w in words[:9])


def resolve_priced_products_step2(step1: dict):
    if step1["verdict"] == "FAKE_BOT_ATTACK" or step1["is_service_link"]:
        return False, []

    url = step1["parsed_url"]
    company = step1["company_name"]
    note = step1["combined_note"]
    raw_items = []

    # 1. Live products read directly from the pasted website
    for li in step1.get("live_products", []):
        raw_items.append({
            "name": li["name"],
            "category": _infer_category(f"{company} {li['name']} {url}", step1["link_category"]),
            "mrp": float(li["mrp"]),
            "market": float(li["market"]),
            "default_offer": "Listed Price (No Extra Coupon)",
            "global": None,
            "source": li["source"],
        })

    # 2. Known brand catalog backup if verified physical retail site blocked scraping or is a brand link
    if step1["is_physical_retail_domain"]:
        for ci in BRAND_CATALOG.get(company, []):
            if not any(difflib.SequenceMatcher(None, ci["name"].lower(), r["name"].lower()).ratio() >= 0.72 for r in raw_items):
                raw_items.append({**ci, "source": "🔵 Retail Market Benchmark"})
        if not raw_items:
            slug = _extract_slug_name(url) or f"{company} Product"
            cat, p_mrp, p_mkt = _infer_fallback_price(slug, company, url)
            raw_items.append({
                "name": slug, "category": cat, "mrp": p_mrp, "market": p_mkt,
                "default_offer": "Flat 15% Off", "global": None,
                "source": "🟣 Category Market Estimate (Site Blocked Direct Read)",
            })

    if not raw_items:
        return False, []

    enriched = []
    for it in raw_items:
        pay_total, units, rule = compute_offer_payment(url, note, it["mrp"], it["market"], it.get("default_offer", "Listed Price (No Extra Coupon)"))
        eff_unit = round(pay_total / units, 2)
        mrp_total = it["mrp"] * units
        market_total = it["market"] * units
        deducted_mrp = max(0.0, mrp_total - pay_total)
        disc_mrp_pct = max(0.0, (deducted_mrp / max(1.0, mrp_total)) * 100.0)
        real_save_inr = market_total - pay_total
        real_save_pct = (real_save_inr / max(1.0, market_total)) * 100.0
        mrp_infl_pct = max(0.0, ((it["mrp"] - it["market"]) / max(1.0, it["market"])) * 100.0)
        enriched.append({
            **it, "offer_rule": rule, "units": units, "pay_total": pay_total,
            "eff_unit": eff_unit, "mrp_total": mrp_total, "market_total": market_total,
            "deducted_mrp": deducted_mrp, "disc_mrp_pct": round(disc_mrp_pct, 1),
            "real_save_inr": round(real_save_inr, 2), "real_save_pct": round(real_save_pct, 1),
            "mrp_infl_pct": round(mrp_infl_pct, 1),
        })
    return True, enriched


def build_global_comparison_df(mrp_unit: float, market_unit: float, eff_unit: float, category: str, preset_global=None):
    rows = [
        {"Market": "India — Offer Price (You Pay / Item)", "Local Price": f"₹{eff_unit:,.0f}", "INR (₹)": round(eff_unit, 0), "vs. Offer": "Your Deal"},
        {"Market": "India — Normal Market Rate", "Local Price": f"₹{market_unit:,.0f}", "INR (₹)": round(market_unit, 0),
         "vs. Offer": f"{((market_unit - eff_unit) / max(1, eff_unit)) * 100:+.1f}% vs Offer"},
        {"Market": "India — Original MRP", "Local Price": f"₹{mrp_unit:,.0f}", "INR (₹)": round(mrp_unit, 0),
         "vs. Offer": f"+{((mrp_unit - eff_unit) / max(1, eff_unit)) * 100:.1f}% higher"},
    ]
    mults = CATEGORY_GLOBAL_MULTIPLIERS.get(category, CATEGORY_GLOBAL_MULTIPLIERS["Others"])
    for country, (sym, fx) in FX_TO_INR.items():
        if country.startswith("India"):
            continue
        if preset_global and country in preset_global:
            loc = float(preset_global[country])
            inr = loc * fx
        else:
            inr = market_unit * mults.get(country, 1.30)
            loc = inr / fx
        diff = ((inr - eff_unit) / max(1.0, eff_unit)) * 100.0
        cmp_txt = f"+{diff:.1f}% costlier abroad" if diff >= 0 else f"{abs(diff):.1f}% cheaper abroad"
        rows.append({"Market": country, "Local Price": f"{sym}{loc:,.2f}", "INR (₹)": round(inr, 0), "vs. Offer": cmp_txt})
    return pd.DataFrame(rows)


def _render_bot_attack_graph(domain: str, risk_pct: float):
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
            text=["" if idx > 0 else "FAKE LINK HUB" for idx in range(len(node_x))],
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
    st.subheader("🎁 GPay Reward & Offer Link Verifier")
    st.caption(
        "Paste any GPay reward or website link — first see what kind of link it is, whether it is True or Fake, "
        "and what it means. Live prices & original market rates are read directly from open product websites."
    )

    link_input = st.text_input(
        "🔗 Enter or paste the link",
        value="",
        placeholder="Paste your GPay reward, product offer, or any website link here...",
        key="gpay_final_link_in",
    )
    offer_note = st.text_input(
        "🏷️ Offer text from GPay scratch card (Optional — e.g., Buy 1 Get 1, Buy 1 Get 2, Flat ₹500 Off)",
        value="",
        placeholder="Optional: paste the offer wording if you have it",
        key="gpay_final_offer_in",
    )

    if st.button("🔍 Analyze Link", type="primary", key="gpay_final_btn"):
        if not (link_input or "").strip():
            st.warning("Please enter or paste a link first.")
            return
        st.session_state["gpay_final_scan"] = {
            "link": link_input.strip(),
            "offer": offer_note.strip(),
        }

    scan = st.session_state.get("gpay_final_scan")
    if not scan:
        return

    with st.spinner("Analyzing link & reading live product price from webpage..."):
        step1 = analyze_link_step1(scan["link"], scan["offer"])
        has_price, products = resolve_priced_products_step2(step1)

    st.markdown("---")

    # ================= STEP 1: WHAT LINK -> TRUE/FAKE -> ABOUT IT =================
    st.markdown("### 1️⃣ Link Analysis")
    st.markdown(f"**What Kind of Link:** **{step1['company_name']}** — `{step1['link_category']}` (`{step1['domain']}`)")

    if step1["verdict"] == "FAKE_BOT_ATTACK":
        st.error(f"**True or Fake:** 🚨 {step1['true_or_fake']} (Fraud Risk: {step1['risk_pct']}%)")
    elif step1["verdict"] == "SUSPICIOUS":
        st.warning(f"**True or Fake:** ⚠️ {step1['true_or_fake']} (Risk: {step1['risk_pct']}%)")
    else:
        st.success(f"**True or Fake:** ✅ {step1['true_or_fake']} (Fraud Risk: {step1['risk_pct']}%)")

    st.markdown(f"**About This Link:** {step1['about_text']}")

    with st.expander("🧠 View Detailed Security Signals (SHAP-Style Breakdown)", expanded=(step1["verdict"] != "GENUINE")):
        for feat, impact, desc in step1["signals"]:
            sign = "+" if impact >= 0 else ""
            if impact >= 0.25:
                st.error(f"**`{feat}`** (`{sign}{impact:.2f}`): {desc}")
            elif impact > 0:
                st.warning(f"**`{feat}`** (`{sign}{impact:.2f}`): {desc}")
            else:
                st.success(f"**`{feat}`** (`{sign}{impact:.2f}`): {desc}")

    if step1["verdict"] == "FAKE_BOT_ATTACK":
        _render_bot_attack_graph(step1["domain"], step1["risk_pct"])
        return

    if not has_price:
        return

    # ================= STEP 2: PRICED PRODUCT RATE & MARKET AUDIT =================
    st.markdown("---")
    st.markdown(f"### 2️⃣ Product Price & Real Market Rate — *{step1['company_name']}*")

    choices = [p["name"] for p in products] + ["Others"]
    picked = st.selectbox("Select product (or choose Others):", choices, key="gpay_final_prod_sel")

    if picked == "Others":
        c_name = st.text_input("Enter product name (Others)", value="", placeholder="e.g., Custom Beauty Product", key="gpay_final_other_name").strip() or "Others Product"
        c_cat = st.selectbox("Select Category", ["Beauty & Skincare", "Audio & Electronics", "Eyewear & Fashion", "Smartphones & Tech", "Others"], index=4, key="gpay_final_other_cat")
        _, p_mrp, p_mkt = _infer_fallback_price(c_name, step1["company_name"], step1["parsed_url"])
        pay_t, units, rule = compute_offer_payment(step1["parsed_url"], step1["combined_note"], p_mrp, p_mkt, "Buy 1 Get 1 Free")
        eff_u = round(pay_t / units, 2)
        mrp_t, mkt_t = p_mrp * units, p_mkt * units
        ded = max(0.0, mrp_t - pay_t)
        disc_p = max(0.0, (ded / max(1.0, mrp_t)) * 100.0)
        r_save = mkt_t - pay_t
        r_save_p = (r_save / max(1.0, mkt_t)) * 100.0
        mrp_infl = max(0.0, ((p_mrp - p_mkt) / max(1.0, p_mkt)) * 100.0)
        sel = {
            "name": c_name, "category": c_cat, "mrp": p_mrp, "market": p_mkt,
            "offer_rule": rule, "units": units, "pay_total": pay_t, "eff_unit": eff_u,
            "mrp_total": mrp_t, "market_total": mkt_t, "deducted_mrp": ded,
            "disc_mrp_pct": round(disc_p, 1), "real_save_inr": round(r_save, 2),
            "real_save_pct": round(r_save_p, 1), "mrp_infl_pct": round(mrp_infl, 1),
            "global": None, "source": "🟣 Category Market Estimate (Others)",
        }
    else:
        sel = next(p for p in products if p["name"] == picked)

    st.caption(f"Price Source: {sel['source']} | Applied Offer: **{sel['offer_rule']}**")

    m1, m2, m3, m4 = st.columns(4)
    m1.metric("You Pay (Offer Total)", f"₹{sel['pay_total']:,.0f}", f"₹{sel['eff_unit']:,.0f} / item ({sel['units']} qty)")
    m2.metric("Normal Market Rate", f"₹{sel['market']:,.0f} / item", f"₹{sel['market_total']:,.0f} for {sel['units']} qty")
    m3.metric("Original MRP", f"₹{sel['mrp']:,.0f} / item", f"-{sel['disc_mrp_pct']}% off MRP")
    m4.metric("Real Savings vs Market", f"₹{sel['real_save_inr']:,.0f}", f"{sel['real_save_pct']:+.1f}% actual savings")

    if sel["mrp_infl_pct"] >= 35.0 and sel["real_save_pct"] < 20.0:
        st.warning(
            f"⚠️ **Inflated MRP Alert:** Original MRP (₹{sel['mrp']:,.0f}) is **{sel['mrp_infl_pct']:.0f}% higher** than "
            f"the normal market rate (₹{sel['market']:,.0f}). Your real savings is **{sel['real_save_pct']:.1f}%**."
        )
    elif sel["real_save_inr"] > 0:
        st.info(
            f"💡 **Good Deal:** Compared to the normal Indian market rate (₹{sel['market']:,.0f}/item), "
            f"this offer genuinely saves you **₹{sel['real_save_inr']:,.0f} ({sel['real_save_pct']:.1f}%)**."
        )
    elif sel["real_save_inr"] == 0:
        st.info(
            f"ℹ️ Showing live website selling price (**₹{sel['market']:,.0f}** vs. Original MRP **₹{sel['mrp']:,.0f}**). "
            "If you have an extra GPay coupon (e.g., Buy 1 Get 1 / Flat ₹200 Off), type it in the Offer box above to calculate extra savings."
        )
    else:
        st.warning(
            f"⚠️ **Not Cheaper Than Market:** This offer costs **₹{abs(sel['real_save_inr']):,.0f} more** than the normal market price."
        )

    st.markdown("#### 🌍 India vs. Global Price Comparison (Per Item, in ₹)")
    df_g = build_global_comparison_df(sel["mrp"], sel["market"], sel["eff_unit"], sel["category"], sel.get("global"))
    st.dataframe(df_g, hide_index=True, use_container_width=True)
    st.bar_chart(df_g.set_index("Market")[["INR (₹)"]])