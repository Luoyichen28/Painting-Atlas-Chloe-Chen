"""Triptych window for Painting Atlas (Streamlit).

Put this file and atlas_viewer.html in the same folder as app.py
(museum_interface/). The window is shown from the first page load; it stays
empty until a painting has been analyzed, then shows the source, colour
blocks and depth cubes.
"""
import base64
import json
import mimetypes
from pathlib import Path

import streamlit as st
import streamlit.components.v1 as components

HERE = Path(__file__).resolve().parent
VIEWER = HERE / "atlas_viewer.html"
SELECTED = HERE / "blender_output" / "selected_result.json"
PLACEHOLDER = "/*__ATLAS_DATA__*/null"
SCROLL_JS = (
    "<script>try{window.parent.document.querySelector('iframe')"
    ".scrollIntoView({behavior:'smooth',block:'start'})}catch(e){}</script>"
)


def _payload(item=None, from_file=False):
    """Return the viewer data, or None when there is nothing to show yet."""
    if item is None:
        if not from_file or not SELECTED.exists():
            return None
        item = json.loads(SELECTED.read_text(encoding="utf-8"))
    if not item.get("analysis"):
        return None
    data = dict(item)
    image = Path(str(item.get("image_path", "")))
    if image.is_file():
        mime = mimetypes.guess_type(image.name)[0] or "image/jpeg"
        data["image_data"] = f"data:{mime};base64," + base64.b64encode(image.read_bytes()).decode()
    return data


def show_triptych(item=None, height=1150, scroll=False, from_file=False):
    """Render the three-part window.

    item: the dict that is written to selected_result.json (it must contain
          "analysis"). With no item the window is shown empty.
    scroll: scroll the page to the window once (use right after a new analysis).
    from_file: when there is no item, show the latest selected_result.json instead.
    """
    if not VIEWER.exists():
        st.error(f"Could not find {VIEWER.name}. Put it in the same folder as app.py.")
        return
    data = _payload(item, from_file)
    safe = json.dumps(data, ensure_ascii=False).replace("</", "<\\/") if data else "null"
    html = VIEWER.read_text(encoding="utf-8").replace(PLACEHOLDER, safe)
    components.html(html, height=height, scrolling=True)
    if scroll and data:
        components.html(SCROLL_JS, height=0)
