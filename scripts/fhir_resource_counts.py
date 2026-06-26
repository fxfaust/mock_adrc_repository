import json
from pathlib import Path
import pandas as pd

FHIR_DIR = Path(__file__).parent.parent / "synthea-output" / "fhir"


def count_resources(synthea_output_path: Path) -> dict:
    with open(synthea_output_path) as f:
        bundle = json.load(f)
    counts = {}
    for entry in bundle.get("entry", []):
        rtype = entry["resource"]["resourceType"]
        counts[rtype] = counts.get(rtype, 0) + 1
    return counts


rows = []
for path in sorted(FHIR_DIR.glob("*.json")):
    counts = count_resources(path)
    counts["_file"] = path.name
    rows.append(counts)

df = pd.DataFrame(rows).set_index("_file").fillna(0).astype(int)
df = df[sorted(df.columns)]
df.to_csv('fake_patients_fhir_resources.csv', index=True)

print(f"\n{len(df)} patients | {len(df.columns)} resource types")