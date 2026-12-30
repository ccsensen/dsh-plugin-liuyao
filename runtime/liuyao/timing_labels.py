"""Keep the wire labels of stored charts stable across citation lookups."""
from .assets import load_json

TIMING_EXCERPTS = load_json("annotations/timing-links.json")
TIMING_LABELS = {code: label for label, code in TIMING_EXCERPTS.items()}
if len(TIMING_LABELS) != len(TIMING_EXCERPTS):
    raise ValueError("Duplicate timing reference")
