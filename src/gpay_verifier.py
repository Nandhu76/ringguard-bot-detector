def _clear_gpay_inputs():
    st.session_state["gpay_v5_link_in"] = ""
    st.session_state["gpay_v5_offer_in"] = ""
    st.session_state.pop("gpay_v5_scan", None)
    st.session_state.pop("gpay_v5_other_name", None)


def render_gpay_verifier_tab():
    st.subheader("🎁 GPay Reward & Offer Link Verifier")
    st.caption(
        "Paste any GPay reward or website link — see whether the link is valid, what brand/campaign it is, "
        "whether it is True or Fake, and (for product links) real market rates vs. MRP & Global prices."
    )

    if "gpay_v5_link_in" not in st.session_state:
        st.session_state["gpay_v5_link_in"] = ""
    if "gpay_v5_offer_in" not in st.session_state:
        st.session_state["gpay_v5_offer_in"] = ""

    link_input = st.text_input(
        "🔗 Enter or paste the link",
        placeholder="Paste your GPay reward, product offer, or any website link here...",
        key="gpay_v5_link_in",
    )
    offer_note = st.text_input(
        "🏷️ GPay Scratch Card Offer Text (Optional — e.g., Buy 1 Get 1, Flat ₹200 Off, ₹500 Voucher)",
        placeholder="Optional: paste the coupon / offer wording if you have it",
        key="gpay_v5_offer_in",
    )

    col_analyze, col_clear = st.columns([2, 1])
    with col_analyze:
        analyze_clicked = st.button("🔍 Analyze Link", type="primary", key="gpay_v5_btn", use_container_width=True)
    with col_clear:
        st.button("🧹 Clear", key="gpay_v5_clear_btn", on_click=_clear_gpay_inputs, use_container_width=True)

    if analyze_clicked:
        if not (link_input or "").strip():
            st.warning("Please enter or paste a link first.")
            return
        st.session_state["gpay_v5_scan"] = {
            "link": link_input.strip(),
            "offer": offer_note.strip(),
        }