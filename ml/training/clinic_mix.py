"""Add a clinic export (dentist-reviewed labels) to the public training mix.

Standard library only, so the same file runs on Kaggle, Colab or a rented GPU:
copy it next to the export (``notebooks/upload_clinic_export.py`` does) and::

    import clinic_mix
    export = clinic_mix.find_export(Path("/kaggle/input"))
    mix = clinic_mix.stage(export, WORK / "datasets", oversample=3)
    train_list, val_list = clinic_mix.merge(train_list, val_list, mix)

The export comes from ``backend/scripts/export_training_set.py``. Its ``test``
split is the clinic's locked test set: it is never staged, and ``merge`` refuses
to return a list that contains any of its images.
"""

import json
import os
from collections import Counter
from dataclasses import dataclass, field
from pathlib import Path

CLASS_NAMES = ("Impacted", "Caries", "Periapical Lesion", "Deep Caries")


@dataclass
class Mix:
    train: list = field(default_factory=list)
    val: list = field(default_factory=list)
    locked: set = field(default_factory=set)  # stems of the locked test images
    record: dict = field(default_factory=dict)


def find_export(root):
    """The one export folder (it holds manifest.json and data.yaml) under ``root``."""
    found = sorted(
        p.parent for p in Path(root).rglob("manifest.json") if (p.parent / "data.yaml").exists()
    )
    if len(found) != 1:
        raise ValueError(
            f"expected exactly one clinic export under {root}, found {len(found)}: "
            "upload only the newest snapshot (each one already holds every completed review)"
        )
    return found[0]


def _check_classes(export):
    names = []
    for line in (export / "data.yaml").read_text().splitlines():
        key, _, value = line.strip().partition(":")
        if key.isdigit():
            names.append(value.strip())
    if tuple(names) != CLASS_NAMES:
        raise ValueError(f"export classes {names} differ from the model's {list(CLASS_NAMES)}")


def stage(export, work, oversample=3):
    """Link the export's train and val images into ``work/clinic`` and list them.

    Clinic radiographs are the target domain but few, so each train image is
    listed ``oversample`` times.
    """
    export, root = Path(export), Path(work) / "clinic"
    _check_classes(export)
    manifest = json.loads((export / "manifest.json").read_text())
    mix = Mix(locked={p.stem for p in (export / "images" / "test").glob("*.png")})
    boxes = Counter()
    for split in ("train", "val"):
        for kind in ("images", "labels"):
            (root / kind / split).mkdir(parents=True, exist_ok=True)
        for image in sorted((export / "images" / split).glob("*.png")):
            label = export / "labels" / split / f"{image.stem}.txt"
            lines = [x for x in label.read_text().splitlines() if x.strip()]
            for x in lines:
                class_id = int(x.split()[0])
                if not 0 <= class_id < len(CLASS_NAMES):
                    raise ValueError(f"{label}: class {class_id} out of range")
                if split == "train":
                    boxes[CLASS_NAMES[class_id]] += 1
            for src, dst in (
                (image, root / "images" / split / image.name),
                (label, root / "labels" / split / label.name),
            ):
                if not dst.exists():
                    os.symlink(src.resolve(), dst)
            staged = str(root / "images" / split / image.name)
            if split == "train":
                mix.train += [staged] * oversample
            else:
                mix.val.append(staged)
    mix.record = {
        "snapshot": manifest["snapshot"],
        "images": dict(Counter(i["split"] for i in manifest["images"])),
        "train_boxes": dict(boxes),
        "oversample": oversample,
    }
    return mix


def merge(base_train, base_val, mix):
    """The public lists plus the clinic's, after checking nothing locked or shared leaked in."""
    train, val = list(base_train) + mix.train, list(base_val) + mix.val
    stems = lambda paths: {Path(p).stem for p in paths}  # noqa: E731
    leaked = (stems(train) | stems(val)) & mix.locked
    if leaked:
        raise ValueError(f"{len(leaked)} locked test image(s) would be trained or validated on")
    shared = stems(train) & stems(val)
    if shared:
        raise ValueError(f"{len(shared)} image(s) are in both train and val")
    return train, val
