from pathlib import Path
import json
import numpy as np
import pandas as pd
import streamlit as st
import torch
import torch.nn.functional as F
from PIL import Image
from transformers import CLIPModel, CLIPProcessor
from atlas_triptych import show_triptych

ROOT = Path(__file__).resolve().parent
IMAGE_ROOT = ROOT / "data" / "images"
CSV_PATH = ROOT / "data" / "metadata" / "paintings.csv"
MODEL_ID = "openai/clip-vit-base-patch32"
SEGMENTATION_MODEL_ID = "yolo26n-seg.pt"
DEPTH_MODEL_ID = "depth-anything/Depth-Anything-V2-Small-hf"

def feature_tensor(output):
    # Transformers 5.x wraps projected CLIP features in BaseModelOutputWithPooling.
    return output.pooler_output if hasattr(output, "pooler_output") else output

@st.cache_resource(show_spinner=False)
def load_subject_models():
    from ultralytics import YOLO
    from transformers import AutoImageProcessor, AutoModelForDepthEstimation

    device = "cuda" if torch.cuda.is_available() else "cpu"
    segmenter = YOLO(SEGMENTATION_MODEL_ID)
    depth_processor = AutoImageProcessor.from_pretrained(DEPTH_MODEL_ID)
    depth_model = AutoModelForDepthEstimation.from_pretrained(DEPTH_MODEL_ID).to(device).eval()
    return segmenter, depth_processor, depth_model, device

def analyze_selected_painting(item):
    segmenter, depth_processor, depth_model, device = load_subject_models()
    image = Image.open(item["image_path"]).convert("RGB")
    image_width, image_height = image.size
    long_side = 48
    if image_width >= image_height:
        grid_width = long_side
        grid_height = max(20, round(long_side * image_height / image_width))
    else:
        grid_height = long_side
        grid_width = max(20, round(long_side * image_width / image_height))

    predictions = segmenter.predict(
        source=np.asarray(image), imgsz=640, conf=0.20, retina_masks=True, verbose=False
    )[0]
    objects = []
    if predictions.masks is not None and predictions.boxes is not None:
        mask_data = predictions.masks.data.cpu().numpy()
        confidences = predictions.boxes.conf.cpu().tolist()
        classes = predictions.boxes.cls.cpu().tolist()
        boxes = predictions.boxes.xyxy.cpu().tolist()
        order = sorted(range(len(confidences)), key=lambda i: confidences[i], reverse=True)
        for index in order[:12]:
            mask_image = Image.fromarray((mask_data[index] > 0.5).astype(np.uint8) * 255)
            mask_small = mask_image.resize((grid_width, grid_height), Image.Resampling.NEAREST)
            mask = [value > 127 for value in mask_small.getdata()]
            if sum(mask) < 4:
                continue
            box = boxes[index]
            objects.append({
                "label": predictions.names[int(classes[index])],
                "confidence": round(float(confidences[index]), 4),
                "bbox": [round(box[0] / image_width, 5), round(box[1] / image_height, 5),
                         round(box[2] / image_width, 5), round(box[3] / image_height, 5)],
                "mask": mask,
            })

    with torch.inference_mode():
        inputs = depth_processor(images=image, return_tensors="pt").to(device)
        prediction = depth_model(**inputs).predicted_depth
        depth_grid = F.interpolate(
            prediction.unsqueeze(1), size=(grid_height, grid_width),
            mode="bicubic", align_corners=False
        )[0, 0]
    depth_min, depth_max = depth_grid.min(), depth_grid.max()
    depth_grid = (depth_grid - depth_min) / (depth_max - depth_min + 1e-8)
    colors = np.asarray(image.resize((grid_width, grid_height), Image.Resampling.BILINEAR), dtype=np.uint8)
    return {
        "grid_width": grid_width,
        "grid_height": grid_height,
        "objects": objects,
        "depth": [round(float(v), 4) for v in depth_grid.cpu().flatten()],
        "colors": colors.reshape(-1, 3).tolist(),
        "segmentation_model": SEGMENTATION_MODEL_ID,
        "depth_model": DEPTH_MODEL_ID,
        "depth_note": "relative monocular depth; larger values indicate nearer regions",
    }

def send_to_blender(item, blender_dir):
    analysis = analyze_selected_painting(item)
    payload = {**item, "analysis": analysis}
    selected_path = blender_dir / "selected_result.json"
    pending_path = blender_dir / "selected_result.tmp"
    pending_path.write_text(json.dumps(payload, ensure_ascii=False), encoding="utf-8")
    pending_path.replace(selected_path)
    # Keep the latest result so the page can show the triptych without reading the file again.
    st.session_state["atlas_payload"] = payload
    st.session_state["atlas_fresh"] = True
    return len(analysis["objects"])

st.set_page_config(page_title="Painting Atlas", page_icon="🖼️", layout="wide")
st.title("Painting Atlas")
st.caption("Search a small collection of public-domain paintings by words or visual meaning.")
triptych_slot = st.container()  # the triptych window lives here from the first page load; filled at the end of the script

@st.cache_data

def load_catalog():
    if not CSV_PATH.exists():
        return pd.DataFrame()
    df = pd.read_csv(CSV_PATH).astype(object)
    df = df.where(pd.notna(df), "")
    df["full_path"] = df["image_path"].map(lambda p: str(ROOT / str(p).replace("/", "/")))
    return df[df["full_path"].map(lambda p: Path(p).exists())].reset_index(drop=True)

@st.cache_resource(show_spinner="Loading CLIP and preparing image features…")
def load_clip_index(image_paths):
    device = "cuda" if torch.cuda.is_available() else "cpu"
    processor = CLIPProcessor.from_pretrained(MODEL_ID)
    model = CLIPModel.from_pretrained(MODEL_ID).to(device).eval()
    vectors = []
    with torch.inference_mode():
        for path in image_paths:
            image = Image.open(path).convert("RGB")
            inputs = processor(images=image, return_tensors="pt").to(device)
            features = feature_tensor(model.get_image_features(**inputs))
            features = features / features.norm(dim=-1, keepdim=True)
            vectors.append(features.cpu())
    return processor, model, torch.cat(vectors, dim=0), device

catalog = load_catalog()
if catalog.empty:
    st.error(
        "No paintings were found. Download the Painting Atlas dataset from the project's "
        "OneDrive link and extract it into this project folder, preserving the data/images "
        "and data/metadata folders. Alternatively, run download_dataset.py to fetch the "
        "public-domain collection from The Met."
    )
    st.stop()

st.sidebar.header("Search settings")
mode = st.sidebar.radio("Search mode", ["Text search", "CLIP meaning search"])
limit = st.sidebar.slider("Number of results", 4, min(40, len(catalog)), min(12, len(catalog)))
query = st.text_input("Describe what you want to find", placeholder="e.g. a quiet landscape with a river")

if query.strip():
    if mode == "Text search":
        fields = ["title", "artist", "date", "medium", "culture"]
        searchable = catalog[fields].astype(str).agg(" ".join, axis=1).str.casefold()
        mask = searchable.str.contains(query.strip().casefold(), regex=False)
        results = catalog[mask].head(limit).copy()
        results["score"] = None
        st.caption(f"Keyword matches: {len(results)}")
    else:
        try:
            processor, model, image_vectors, device = load_clip_index(tuple(catalog["full_path"].tolist()))
            inputs = processor(text=[query], return_tensors="pt", padding=True, truncation=True).to(device)
            with torch.inference_mode():
                text_vector = feature_tensor(model.get_text_features(**inputs))
                text_vector = text_vector / text_vector.norm(dim=-1, keepdim=True)
                scores = (image_vectors.to(device) @ text_vector.T).squeeze(1).cpu()
            results = catalog.copy()
            results["score"] = scores.tolist()
            results = results.sort_values("score", ascending=False).head(limit)
            st.caption(f"CLIP semantic matches · checkpoint: {MODEL_ID}")
        except Exception as exc:
            st.error(f"Could not load CLIP. Check the internet connection for the first model download. Details: {exc}")
            st.stop()
    if results.empty:
        st.info("No matches. Try another search phrase.")
    else:
        blender_dir = ROOT / "blender_output"
        blender_dir.mkdir(parents=True, exist_ok=True)
        gallery_items = []
        for _, item in results.iterrows():
            gallery_items.append({
                "title": str(item["title"]),
                "artist": str(item["artist"]),
                "date": str(item["date"]),
                "image_path": str(Path(item["full_path"]).resolve()),
                "score": float(item["score"]) if item["score"] is not None else None,
                "query": query.strip(),
            })
        gallery_json = json.dumps(gallery_items, ensure_ascii=False, indent=2)
        (blender_dir / "current_results.json").write_text(gallery_json, encoding="utf-8")
        st.download_button("Download results JSON", gallery_json, file_name="painting_atlas_results.json", mime="application/json")
        st.subheader("Choose one painting to deconstruct in Blender")
        selected_index = st.selectbox(
            "Search results",
            options=list(range(len(gallery_items))),
            format_func=lambda i: f"{i + 1}. {gallery_items[i]['title']} — {gallery_items[i]['artist']}",
            label_visibility="collapsed",
            key="atlas_selected_result_index",
        )
        chosen = gallery_items[selected_index]
        preview_col, info_col = st.columns([1, 2])
        with preview_col:
            st.image(chosen["image_path"], width="stretch")
        with info_col:
            st.markdown(f"### {chosen['title']}")
            st.write(f"{chosen['artist']} · {chosen['date']}")
            st.write("The app will identify recognizable people and objects, estimate relative depth, and send both to Blender to rebuild the subjects as coloured cubes arranged from foreground to background.")
            if st.button("Send selected painting to Blender", type="primary"):
                try:
                    with st.spinner("Recognizing subjects and estimating image depth. First use downloads the models…"):
                        count = send_to_blender(chosen, blender_dir)
                    st.success(f"Sent {chosen['title']} to Blender · {count} detected subjects.")
                except Exception as exc:
                    st.error(f"Could not analyze this painting. Check model installation and internet access. Details: {exc}")
        cols = st.columns(4)
        st.caption("To send a specific result, use the button directly beneath that painting's card.")
        for i, (_, row) in enumerate(results.iterrows()):
            with cols[i % 4]:
                st.image(row["full_path"], width="stretch")
                st.markdown(f"**{row['title']}**")
                st.caption(f"{row['artist']} · {row['date']}")
                if row["score"] is not None:
                    st.caption(f"CLIP similarity: {row['score']:.3f}")
                if row["object_url"]:
                    st.markdown(f"[Met collection record]({row['object_url']})")
                card_item = gallery_items[i]
                if st.button(
                    "Analyze and send this painting",
                    key=f"atlas_send_{Path(card_item['image_path']).stem}",
                ):
                    try:
                        with st.spinner("Recognizing subjects and estimating depth…"):
                            count = send_to_blender(card_item, blender_dir)
                        st.success(f"Sent **{card_item['title']}** · {count} detected subjects.")
                    except Exception as exc:
                        st.error(f"Could not analyze this painting. Details: {exc}")
else:
    st.info("Enter a title, artist, material, or a visual description to begin.")
    st.write(f"Collection ready: **{len(catalog)} paintings**")
    st.dataframe(catalog[["title", "artist", "date", "medium"]], width="stretch", hide_index=True)

# The triptych window is part of the page from the first load.
# It is filled here, after any Send button above has run, so a new result shows immediately.
with triptych_slot:
    st.subheader("Deconstruction: source, colour blocks, depth cubes")
    show_triptych(
        st.session_state.get("atlas_payload"),
        scroll=st.session_state.pop("atlas_fresh", False),
    )
    try:
        st.page_link("pages/Compose.py", label="Open the composing page")
    except Exception:
        st.caption("Composing page not found. Put Compose.py in a folder named pages next to app.py, then restart Streamlit.")
