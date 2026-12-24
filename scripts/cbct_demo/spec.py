"""Hand-placed content for the CBCT concept preview.

The findings below are SIMULATED detections: no model produced them. Each one was placed by
reading the sample scan, on a real feature of this scan (a root-filled molar, roots near the
nerve canal and the sinus floor, a partly opacified sinus, metal artefacts), because these are
the things dentists say are hard to read on CBCT. The nerve canal paths are hand-traced
approximations, not segmentations.

Coordinates are voxel indices [x, y, z] in the ORIGINAL sample volume (0.5 mm isotropic,
LPS: x -> patient left, y -> posterior, z -> superior). build_assets.py crops the volume
and shifts every coordinate by CROP_VOX[0].
"""

SOURCE = "3D Slicer sample data (PreDentalSurgery CBCT)"
LICENCE = "public sample used for demonstration only"
STUDY = {
    "label": "Sample CBCT study",
    "acquired": "sample",
    "field_of_view": "Large field of view, both jaws",
}

# Crop to the jaws and maxillary sinuses: (x0, y0, z0) to (x1, y1, z1), voxels of the original.
CROP_VOX = ((80, 60, 25), (280, 230, 195))
LOW_PCT, HIGH_PCT = 0.5, 99.95
BONE_ISO = 80  # on the uint8 scale; checked against the rendered surface
TEETH_ISO = 135  # dense enough to keep teeth (and metal) only
MESH_STEP = 1
MESH_KEEP_COMPONENTS = 2
WINDOWS = {"bone": [28, 150], "soft": [5, 85]}

# Dental arch through the teeth, axial plane, (x, y), patient right to patient left.
ARCH_CONTROL_XY = [
    [122, 172],
    [128, 145],
    [140, 118],
    [156, 100],
    [178, 92],
    [200, 100],
    [216, 118],
    [228, 145],
    [236, 172],
]
PANO_Z_RANGE = (30, 190)
PANO_SLAB_MM = 16.0
PANO_SCALE = 3  # panoramic pixels per voxel
DEFAULT_CURSOR = [232, 150, 68]

# Inferior alveolar canals, hand-traced through the mandibular body below the molar roots,
# from the ramus forward to the mental foramen region.
NERVE_CANALS = {
    "left": [[247, 184, 80], [245, 166, 66], [238, 150, 51], [228, 135, 50], [216, 118, 54]],
    "right": [[108, 184, 80], [112, 166, 66], [119, 150, 51], [129, 135, 50], [142, 118, 54]],
}


def _canal_distance(f, nearest_canal_mm, _spacing):
    gap = max(0.0, nearest_canal_mm(f["center"]) - f["radius_mm"])
    return "in contact" if gap < 0.5 else f"{gap:.1f} mm"


AMOX = {
    "drug_name": "Amoxicillin",
    "indication_type": "active_infection",
    "dosage": "500 mg",
    "frequency": "every 8 hours",
    "when": "only with swelling or systemic signs",
}
IBU = {
    "drug_name": "Ibuprofen",
    "indication_type": "pain_management",
    "dosage": "400 mg",
    "frequency": "every 6 hours as needed",
    "when": "for pain",
}

FINDINGS = [
    {
        "id": "rct-36",
        "category": "periapical",
        "title": "Root-filled tooth: check the apex",
        "tooth": "36",
        "region": "Lower left first molar with crown and root canal filling",
        "severity": "moderate",
        "confidence": 0.93,
        "center": [232, 150, 60],
        "radius_mm": 3.5,
        "measurements": [("Apex to nerve canal", _canal_distance), ("Restoration", "metal crown")],
        "explanation": (
            "The bright white lines inside the roots are a root canal filling, and the crown is metal. Root-filled teeth "
            "can keep a hidden infection at the root tip. On CBCT look for a dark halo around the apex that breaks the thin "
            "white line of bone (lamina dura); compare it with the neighbouring teeth."
        ),
        "where_to_look": "Sagittal view: follow each root down to its tip. The metal crown throws streaks, so judge the apex well below the crown.",
        "suggested_action": "Correlate with symptoms and percussion. If a periapical radiolucency is confirmed: root canal retreatment or endodontic referral.",
        "treatment_category": "endodontic",
        "drugs": [AMOX, IBU],
    },
    {
        "id": "ian-37",
        "category": "canal",
        "title": "Roots close to the nerve canal",
        "tooth": "37",
        "region": "Lower left second molar, roots above the inferior alveolar canal",
        "severity": "high",
        "confidence": 0.86,
        "center": [241, 164, 66],
        "radius_mm": 3.0,
        "measurements": [("Root to nerve canal", _canal_distance)],
        "explanation": (
            "The yellow line is the inferior alveolar nerve canal. On a panoramic X-ray the roots and the canal overlap, "
            "so you cannot tell how close they are. CBCT shows the real 3D gap, which decides how safe an extraction, "
            "implant or deep surgery is here."
        ),
        "where_to_look": "Coronal view through the roots: the canal is a small dark circle with a white rim. An intact rim between root and canal is reassuring.",
        "suggested_action": "Before any surgery on 37, plan around the canal position and record nerve-injury risk in the consent.",
        "treatment_category": "surgical planning",
        "drugs": [IBU],
    },
    {
        "id": "sinus-26",
        "category": "sinus",
        "title": "Roots near the sinus floor",
        "tooth": "26",
        "region": "Upper left first molar, below the left maxillary sinus",
        "severity": "moderate",
        "confidence": 0.81,
        "center": [228, 160, 146],
        "radius_mm": 3.5,
        "measurements": [("Root tip to sinus floor", "≈ 6 mm"), ("Sinus", "clear (air)")],
        "explanation": (
            "The dark space above the tooth is the air-filled maxillary sinus. When roots sit close to its floor, an "
            "extraction can open a hole into the sinus, and an implant may need a sinus lift."
        ),
        "where_to_look": "Coronal view above the upper molar: find the thin white sinus floor and measure from the root tip to it.",
        "suggested_action": "If extracting 26: plan an atraumatic extraction and check for an oro-antral communication. For an implant: assess bone height first.",
        "treatment_category": "surgical planning",
        "drugs": [],
    },
    {
        "id": "sinus-r",
        "category": "sinus",
        "title": "Possible opacity in the right sinus",
        "tooth": "16",
        "region": "Right maxillary sinus, above the upper right molars",
        "severity": "moderate",
        "confidence": 0.74,
        "center": [125, 166, 174],
        "radius_mm": 7.0,
        "measurements": [("Compared with left", "less air, soft-tissue density")],
        "explanation": (
            "The right sinus is greyer than the clear black left sinus, suggesting thickened lining or fluid. It is easy to "
            "miss because dentists look at the teeth first, and it can come from an infected upper molar (odontogenic sinusitis)."
        ),
        "where_to_look": "Switch to the soft-tissue window and compare both sinuses in the coronal view at the same level.",
        "suggested_action": "Examine the upper right molars for a dental cause; refer to ENT if there are symptoms or no dental source.",
        "treatment_category": "monitoring",
        "drugs": [],
    },
    {
        "id": "artefact-46",
        "category": "artefact",
        "title": "Metal streak artefact",
        "tooth": "46",
        "region": "Around the metal crown of the lower right first molar and the orthodontic brackets",
        "severity": "low",
        "confidence": 0.97,
        "center": [128, 128, 100],
        "radius_mm": 4.0,
        "measurements": [("Cause", "metal crown + brackets")],
        "explanation": (
            "This patient has orthodontic brackets on every tooth and metal crowns. Metal throws bright and dark streaks across CBCT images. The streaks can look like decay, "
            "a fracture or bone loss even when the tooth is healthy, a very common source of misreading."
        ),
        "where_to_look": "Scroll a few slices up and down: real structures stay consistent between slices, artefacts change direction.",
        "suggested_action": "Do not diagnose inside the streaks; confirm clinically or with a periapical X-ray.",
        "treatment_category": "no treatment",
        "drugs": [],
    },
]

CHECKLIST = [
    {
        "id": "quality",
        "label": "Image quality and artefacts",
        "hint": "Motion, metal streaks, field of view",
        "finding_ids": ["artefact-46"],
        "goto": [128, 128, 100],
    },
    {
        "id": "upper",
        "label": "Upper teeth and roots",
        "hint": "Crowns, roots, root fillings",
        "finding_ids": [],
        "goto": [178, 110, 122],
    },
    {
        "id": "lower",
        "label": "Lower teeth and roots",
        "hint": "Impactions, resorption, fractures",
        "finding_ids": [],
        "goto": [178, 110, 88],
    },
    {
        "id": "apices",
        "label": "Root tips (periapical areas)",
        "hint": "Dark halos at the apex, especially root-filled teeth",
        "finding_ids": ["rct-36"],
        "goto": [232, 150, 60],
    },
    {
        "id": "canal",
        "label": "Nerve canals",
        "hint": "Course and distance to roots",
        "finding_ids": ["ian-37"],
        "goto": [241, 164, 66],
    },
    {
        "id": "sinus",
        "label": "Maxillary sinuses",
        "hint": "Compare both sides in the soft-tissue window",
        "finding_ids": ["sinus-26", "sinus-r"],
        "goto": [125, 166, 174],
    },
]
