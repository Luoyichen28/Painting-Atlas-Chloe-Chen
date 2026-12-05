from __future__ import annotations
import csv, json, time
from pathlib import Path
from urllib.request import Request, urlopen

ROOT = Path(__file__).resolve().parent
IMAGE_DIR = ROOT / "data" / "images"
META_DIR = ROOT / "data" / "metadata"
API = "https://collectionapi.metmuseum.org/public/collection/v1"
SEARCH_API = "https://collectionapi.metmuseum.org/public/collection/v1.1"
TARGET = 40

def get_json(url):
    request = Request(url, headers={"User-Agent": "MuseumInterfaceStudentProject/1.0"})
    with urlopen(request, timeout=30) as response:
        return json.load(response)

def main():
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)
    META_DIR.mkdir(parents=True, exist_ok=True)
    result = get_json(f"{SEARCH_API}/search?departmentId=11&isPublicDomain=true&hasImages=true&q=painting")
    object_ids = result.get("objectIDs") or []
    rows, saved = [], 0
    for object_id in object_ids:
        if saved >= TARGET:
            break
        try:
            obj = get_json(f"{API}/objects/{object_id}")
            image_url = obj.get("primaryImage") or obj.get("primaryImageSmall")
            if not image_url:
                continue
            suffix = Path(image_url.split("?")[0]).suffix or ".jpg"
            image_path = IMAGE_DIR / f"{object_id}{suffix}"
            request = Request(image_url, headers={"User-Agent": "MuseumInterfaceStudentProject/1.0"})
            with urlopen(request, timeout=45) as response:
                image_path.write_bytes(response.read())
            rows.append({"object_id": obj.get("objectID"), "title": obj.get("title", ""), "artist": obj.get("artistDisplayName", ""), "date": obj.get("objectDate", ""), "medium": obj.get("medium", ""), "department": obj.get("department", ""), "culture": obj.get("culture", ""), "image_url": image_url, "image_path": str(image_path.relative_to(ROOT)).replace("\\", "/"), "object_url": obj.get("objectURL", ""), "credit_line": obj.get("creditLine", ""), "is_public_domain": obj.get("isPublicDomain", False)})
            saved += 1
            print(f"[{saved}/{TARGET}] {obj.get('title', '')}")
            time.sleep(0.12)
        except Exception as exc:
            print(f"Skipping object {object_id}: {exc}")
    with (META_DIR / "paintings.csv").open("w", newline="", encoding="utf-8-sig") as handle:
        writer = csv.DictWriter(handle, fieldnames=list(rows[0]) if rows else ["object_id", "title"])
        writer.writeheader()
        writer.writerows(rows)
    print(f"Saved {saved} images and metadata to {ROOT}")
    if not saved:
        raise SystemExit("No images downloaded. Check the network connection and try again.")

if __name__ == "__main__":
    main()



