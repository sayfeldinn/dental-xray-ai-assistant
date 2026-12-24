"""Download a small DENTEX "replay" set for fine-tuning on a laptop.

Fine-tuning only on a clinic's few scans makes a model forget what it knew.
Mixing in public images it was trained on prevents that. The DENTEX training zip
is 10.9 GB; this reads only the disease-labelled panoramas out of it (HTTP range
requests), shrinks them to ``--imgsz`` on the long side and writes a YOLO folder:

    ml/.venv-train/bin/python ml/training/fetch_dentex_replay.py --count 300

Only DENTEX *training* images are used; the locked-50 validation images are a
different zip and are never touched. DENTEX is CC BY-NC-SA 4.0. Re-running
resumes: images already written are skipped.
"""

import argparse
import io
import json
import random
import time
import zipfile
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

URL = "https://huggingface.co/datasets/ibrahimhamamci/DENTEX/resolve/main/DENTEX/training_data.zip"
ANNOTATIONS = "training_data/quadrant-enumeration-disease/train_quadrant_enumeration_disease.json"
IMAGES = "training_data/quadrant-enumeration-disease/xrays/"
DEFAULT_OUT = Path(__file__).resolve().parent / "data" / "dentex_replay"


class HttpFile(io.RawIOBase):
    """A read-only, seekable view of a remote file, fetched in ranges (with a read-ahead)."""

    CHUNK = 1 << 20

    def __init__(self, url, session):
        self.session = session
        head = session.head(url, allow_redirects=True, timeout=60)
        head.raise_for_status()
        self.url, self.size = head.url, int(head.headers["Content-Length"])
        self.pos, self.start, self.buf = 0, -1, b""

    def _get(self, end, tries=6):
        """One range request, retried with backoff: home Wi-Fi drops connections."""
        headers = {"Range": f"bytes={self.pos}-{end}"}
        for attempt in range(tries - 1):
            try:
                return self.session.get(self.url, headers=headers, timeout=300)
            except OSError:  # requests' ConnectionError and Timeout are OSErrors
                time.sleep(min(60, 5 * 2**attempt))
        return self.session.get(self.url, headers=headers, timeout=300)

    def readable(self):
        return True

    def seekable(self):
        return True

    def tell(self):
        return self.pos

    def seek(self, offset, whence=0):
        self.pos = (offset, self.pos + offset, self.size + offset)[whence]
        return self.pos

    def read(self, n=-1):
        n = self.size - self.pos if n is None or n < 0 else min(n, self.size - self.pos)
        if n <= 0:
            return b""
        if not (self.start <= self.pos and self.pos + n <= self.start + len(self.buf)):
            end = min(self.pos + max(n, self.CHUNK), self.size) - 1
            r = self._get(end)
            if r.status_code != 206:
                raise OSError(f"range request refused: HTTP {r.status_code}")
            self.start, self.buf = self.pos, r.content
        i = self.pos - self.start
        data = self.buf[i : i + n]
        self.pos += len(data)
        return data


def yolo_labels(coco):
    """``{file_name: ["class cx cy w h", ...]}`` with the disease class as the YOLO class."""
    images = {i["id"]: i for i in coco["images"]}
    out = {i["file_name"]: [] for i in coco["images"]}
    for ann in coco["annotations"]:
        img = images[ann["image_id"]]
        W, H = img["width"], img["height"]
        x, y, w, h = ann["bbox"]
        x1, y1, x2, y2 = max(0.0, x), max(0.0, y), min(W, x + w), min(H, y + h)
        if x2 - x1 <= 1 or y2 - y1 <= 1:
            continue
        cx, cy = (x1 + x2) / 2 / W, (y1 + y2) / 2 / H
        out[img["file_name"]].append(
            f"{ann['category_id_3']} {cx:.6f} {cy:.6f} {(x2 - x1) / W:.6f} {(y2 - y1) / H:.6f}"
        )
    return out


def choose(labels, count, val_frac, seed):
    """A seeded sample of labelled images, split into train and val."""
    names = sorted(n for n, lines in labels.items() if lines)
    random.Random(seed).shuffle(names)
    names = names[:count]
    n_val = max(1, round(len(names) * val_frac)) if len(names) > 1 else 0
    return {"val": sorted(names[:n_val]), "train": sorted(names[n_val:])}


def shrink(data, imgsz):
    """PNG bytes, scaled so the long side is at most ``imgsz`` (YOLO labels are normalised)."""
    from PIL import Image

    with Image.open(io.BytesIO(data)) as im:
        im = im.convert("L") if im.mode not in ("L", "RGB") else im
        scale = imgsz / max(im.size)
        if scale < 1:
            im = im.resize((round(im.width * scale), round(im.height * scale)), Image.LANCZOS)
        out = io.BytesIO()
        im.save(out, format="PNG", optimize=True)
    return out.getvalue()


def main(argv=None):
    import requests

    ap = argparse.ArgumentParser(description=__doc__.splitlines()[0])
    ap.add_argument("--out", type=Path, default=DEFAULT_OUT)
    ap.add_argument("--count", type=int, default=300, help="images to fetch (705 available)")
    ap.add_argument("--imgsz", type=int, default=1024)
    ap.add_argument("--val-frac", type=float, default=0.1)
    ap.add_argument("--seed", type=int, default=42)
    ap.add_argument("--workers", type=int, default=4)
    args = ap.parse_args(argv)

    session = requests.Session()
    coco = json.loads(zipfile.ZipFile(HttpFile(URL, session)).read(ANNOTATIONS))
    labels = yolo_labels(coco)
    splits = choose(labels, args.count, args.val_frac, args.seed)
    for split in splits:
        for kind in ("images", "labels"):
            (args.out / kind / split).mkdir(parents=True, exist_ok=True)

    def fetch(job):
        split, name = job
        dst = args.out / "images" / split / name
        if not dst.exists():
            archive = zipfile.ZipFile(HttpFile(URL, requests.Session()))  # one per thread
            part = dst.with_suffix(".part")  # renamed when complete, so a resume never
            part.write_bytes(shrink(archive.read(IMAGES + name), args.imgsz))  # trusts half a file
            part.rename(dst)
        (args.out / "labels" / split / f"{Path(name).stem}.txt").write_text(
            "\n".join(labels[name]) + "\n"
        )
        return name

    jobs = [(s, n) for s, names in splits.items() for n in names]
    with ThreadPoolExecutor(args.workers) as pool:
        for i, _ in enumerate(pool.map(fetch, jobs), 1):
            if i % 25 == 0 or i == len(jobs):
                print(f"  {i}/{len(jobs)}", flush=True)

    (args.out / "replay_manifest.json").write_text(
        json.dumps(
            {
                "source": URL,
                "license": "CC BY-NC-SA 4.0 (DENTEX)",
                "seed": args.seed,
                "imgsz": args.imgsz,
                "images": {s: len(n) for s, n in splits.items()},
            },
            indent=2,
        )
        + "\n"
    )
    print(f"Wrote {args.out}")


if __name__ == "__main__":
    main()
