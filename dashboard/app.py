import sys
from pathlib import Path
import streamlit as st

ROOT_DIR = str(Path(__file__).resolve().parent.parent)
if ROOT_DIR not in sys.path:
    sys.path.insert(0, ROOT_DIR)

from src.gpay_verifier import render_gpay_verifier_tab

st.set_page_config(
    page_title="GPay Reward & Offer Verifier",
    page_icon="🎁",
    layout="wide",
)

with st.sidebar:
    st.header("🛡️ GPay Offer Verifier")
    st.caption("Real-time Google Pay Reward Link & Price Auditor")
    st.divider()
    st.markdown(
        """
- ✅ **Live DNS & Domain Safety Check**
- ✅ **Brand Spoofing & Scam Detection**
- ✅ **Affiliate / UTM Tag Decoder**
- ✅ **Live Price & MRP Inflation Audit**
        """
    )

st.title("🎁 GPay Reward & Offer Verifier")
render_gpay_verifier_tab()