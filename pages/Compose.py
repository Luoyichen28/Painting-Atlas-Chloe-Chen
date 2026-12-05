from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

st.set_page_config(page_title="Compose · Painting Atlas", page_icon="🖼️", layout="wide")
st.title("Compose your own painting")
st.page_link("app.py", label="Back to Painting Atlas")

html = (Path(__file__).resolve().parent.parent / "atlas_composer.html").read_text(encoding="utf-8")
components.html(html, height=1000, scrolling=True)
