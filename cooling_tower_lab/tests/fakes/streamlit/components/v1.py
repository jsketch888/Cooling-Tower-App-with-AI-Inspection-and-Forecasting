import streamlit as _st
def html(src, height=None, scrolling=False, **k):
    assert isinstance(src, str) and len(src) > 1000
    assert "window.TOWER_DATA" in src or "window.TRANS" in src or "window.T3D" in src or "window.AI_STATE = {" in src
    _st.CALLS["html"] += 1
    _st.HTML_SIZES.append(len(src))
