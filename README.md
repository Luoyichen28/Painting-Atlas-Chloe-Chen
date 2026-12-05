# Painting Atlas

Painting Atlas is a local Streamlit website for searching a collection of 40 public-domain paintings from The Metropolitan Museum of Art (The Met). It supports catalogue keyword search and CLIP image-meaning search. A selected painting can be analysed with YOLO segmentation and Depth Anything, then passed to Blender to create colour-matched, depth-arranged block geometry.

## Contents

- `app.py`: Streamlit search interface and image analysis.
- `pages/Compose.py`, `atlas_composer.html`: artwork composition page.
- `atlas_triptych.py`, `atlas_viewer.html`: in-page analysis preview.
- `blender_gallery.py`: Blender scene generation script.
- `download_dataset.py`: downloads up to 40 eligible artworks and their metadata from The Met.
- `requirements.txt`: Python dependencies.
- `start_painting_atlas.ps1`: Windows launcher after setup.
- `Painting_Atlas_Project.ipynb`: project workflow notebook.

The image dataset is distributed separately through the public OneDrive link in the project submission. The model checkpoints are downloaded automatically on first use and are not stored in this repository.

## Requirements

- Windows 10/11, macOS, or Linux
- Python 3.11 or 3.12
- Internet access for dataset/model downloads
- Blender for the 3D scene workflow (the website search works without Blender)

The first CLIP search downloads its checkpoint. The first analysis/send operation downloads YOLO and Depth Anything checkpoints. These downloads can take time and require several gigabytes of free disk space. CPU-only systems can run the models, but analysis may be slower.

## Get the dataset

Choose one option:

1. Download `Painting_Atlas_OneDrive_Dataset.zip` from the public OneDrive link supplied with the project, then extract it into the repository's top-level folder. Keep the paths `data/images/` and `data/metadata/paintings.csv` intact.
2. Or run `download_dataset.py` to fetch the 40 public-domain images and metadata directly from The Met. This requires an internet connection and depends on The Met API being available.

If the image files are not in `data/images/`, the app will show a setup message instead of search results.

## Install and run on Windows

Open PowerShell in the repository folder and run:

```powershell
py -3.12 -m venv .venv
.\.venv\Scripts\python.exe -m pip install --upgrade pip
.\.venv\Scripts\python.exe -m pip install -r requirements.txt
.\.venv\Scripts\python.exe -m streamlit run app.py
```

Then open `http://localhost:8501` in a browser. After the environment is installed, the Windows launcher can be started with:

```powershell
.\start_painting_atlas.ps1
```

On macOS/Linux, create a virtual environment with `python3 -m venv .venv`, install dependencies with `.venv/bin/python -m pip install -r requirements.txt`, and run `.venv/bin/python -m streamlit run app.py`.

## Use the Blender workflow

1. Start Painting Atlas and search for a painting.
2. Click **Send selected painting to Blender**. The website analyses it and writes `blender_output/selected_result.json`.
3. In Blender, open `blender_gallery.py` from this repository in the Text Editor and click **Run Script**. Open the file from the project folder on disk; do not run a stale text copy embedded in a `.blend` file.
4. Blender builds or refreshes the `PaintingAtlas_Gallery` collection. The scene contains the source image, sampled colour blocks, and voxel-like blocks for detected subjects arranged using relative depth.

Keep the website and Blender running locally on the same computer for the file handoff. The Blender workflow is a local desktop workflow; deploying the Streamlit website alone does not remotely control Blender.

## Data source

The dataset is queried from [The Met Open Access API](https://metmuseum.github.io/) and contains public-domain artworks with images. Each image filename is its Met object ID. The CSV stores the object ID, title, artist, date, medium, department, culture, image URL/path, collection record URL, credit line, and public-domain status.
