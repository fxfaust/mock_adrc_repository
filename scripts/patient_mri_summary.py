"""
Build a per-patient summary DataFrame from Synthea FHIR bundles.

Columns per patient:
  - Demographics: patient_id, patient_name, birth_date, gender, race, ethnicity
  - Latest diagnosis: latest_diagnosis, latest_diagnosis_snomed, latest_diagnosis_date
  - MS flag: has_ms, ms_onset_date
  - Brain MRI summary: n_brain_mri_studies, first_brain_mri_date, latest_brain_mri_date,
      all_brain_mri_dates (semicolon-separated)
  - Per-study MRI metadata stored as JSON in brain_mri_studies column:
      [{ study_id, study_uid, date, location,
         series_uid, modality, body_site,
         t1_instance_uid, t1_sop_class,
         flair_instance_uid, flair_sop_class }, ...]
"""

import json
from pathlib import Path
from typing import Optional, Tuple

import pandas as pd

FHIR_DIR = Path(__file__).parent.parent / "synthea-output" / "fhir"
BRAIN_MRI_SNOMED = "241598000"
MS_SNOMED = "24700007"


def _coding_codes(coding_list: list) -> list:
    return [c.get("code", "") for c in coding_list]


def _extract_patient(resource: dict) -> dict:
    name_entry = resource.get("name", [{}])[0]
    given = " ".join(name_entry.get("given", []))
    family = name_entry.get("family", "")
    name = f"{given} {family}".strip()

    race = ethnicity = ""
    for ext in resource.get("extension", []):
        url = ext.get("url", "")
        if "us-core-race" in url:
            for sub in ext.get("extension", []):
                if sub.get("url") == "text":
                    race = sub.get("valueString", "")
        elif "us-core-ethnicity" in url:
            for sub in ext.get("extension", []):
                if sub.get("url") == "text":
                    ethnicity = sub.get("valueString", "")

    return {
        "patient_id": resource.get("id", ""),
        "patient_name": name,
        "birth_date": resource.get("birthDate", ""),
        "gender": resource.get("gender", ""),
        "race": race,
        "ethnicity": ethnicity,
    }


def _extract_conditions(resources: list[dict]) -> dict:
    conditions = [r for r in resources if r["resourceType"] == "Condition"]
    if not conditions:
        return {
            "latest_diagnosis": None,
            "latest_diagnosis_snomed": None,
            "latest_diagnosis_date": None,
            "has_ms": False,
            "ms_onset_date": None,
        }

    latest = max(conditions, key=lambda c: c.get("recordedDate", ""))
    latest_coding = latest.get("code", {}).get("coding", [{}])[0]

    ms_conditions = [
        c for c in conditions
        if MS_SNOMED in _coding_codes(c.get("code", {}).get("coding", []))
    ]
    has_ms = bool(ms_conditions)
    ms_onset = min(c.get("onsetDateTime", "") for c in ms_conditions) if ms_conditions else None

    return {
        "latest_diagnosis": latest_coding.get("display"),
        "latest_diagnosis_snomed": latest_coding.get("code"),
        "latest_diagnosis_date": latest.get("recordedDate"),
        "has_ms": has_ms,
        "ms_onset_date": ms_onset,
    }


def _is_brain_mri(resource: dict) -> bool:
    for code_entry in resource.get("procedureCode", []):
        if BRAIN_MRI_SNOMED in _coding_codes(code_entry.get("coding", [])):
            return True
    return False


def _extract_instance(instances: list, title: str) -> Tuple[Optional[str], Optional[str]]:
    for inst in instances:
        if inst.get("title") == title:
            return inst.get("uid"), inst.get("sopClass", {}).get("code")
    return None, None


def _extract_brain_mris(resources: list[dict]) -> dict:
    studies = [r for r in resources if r["resourceType"] == "ImagingStudy" and _is_brain_mri(r)]
    studies.sort(key=lambda s: s.get("started", ""))

    if not studies:
        return {
            "n_brain_mri_studies": 0,
            "first_brain_mri_date": None,
            "latest_brain_mri_date": None,
            "all_brain_mri_dates": None,
            "brain_mri_studies": None,
        }

    study_records = []
    for s in studies:
        identifier = next(
            (i.get("value") for i in s.get("identifier", []) if i.get("use") == "official"),
            None,
        )
        location = s.get("location", {}).get("display")
        all_series = s.get("series", [])
        first_series = all_series[0] if all_series else {}

        t1_series = next(
            (ser for ser in all_series
             if any(inst.get("title") == "T1 Weighted Axial Brain" for inst in ser.get("instance", []))),
            {},
        )
        flair_series = next(
            (ser for ser in all_series
             if any(inst.get("title") == "FLAIR Axial Brain" for inst in ser.get("instance", []))),
            {},
        )
        t1_uid, t1_sop = _extract_instance(t1_series.get("instance", []), "T1 Weighted Axial Brain")
        flair_uid, flair_sop = _extract_instance(flair_series.get("instance", []), "FLAIR Axial Brain")

        study_records.append({
            "study_id": s.get("id"),
            "study_uid": identifier,
            "date": s.get("started"),
            "location": location,
            "t1_series_uid": t1_series.get("uid"),
            "flair_series_uid": flair_series.get("uid"),
            "modality": first_series.get("modality", {}).get("display"),
            "body_site": first_series.get("bodySite", {}).get("display"),
            "t1_instance_uid": t1_uid,
            "t1_sop_class": t1_sop,
            "flair_instance_uid": flair_uid,
            "flair_sop_class": flair_sop,
        })

    dates = [r["date"] for r in study_records]
    return {
        "n_brain_mri_studies": len(study_records),
        "first_brain_mri_date": dates[0],
        "latest_brain_mri_date": dates[-1],
        "all_brain_mri_dates": ";".join(d[:10] for d in dates if d),
        "brain_mri_studies": json.dumps(study_records),
    }


def process_bundle(path: Path) -> Optional[dict]:
    with open(path) as f:
        bundle = json.load(f)

    resources = [e["resource"] for e in bundle.get("entry", [])]
    patient_resources = [r for r in resources if r["resourceType"] == "Patient"]
    if not patient_resources:
        return None

    row = _extract_patient(patient_resources[0])
    row.update(_extract_conditions(resources))
    row.update(_extract_brain_mris(resources))
    row["source_file"] = path.name
    return row


rows = []
for path in sorted(FHIR_DIR.glob("*.json")):
    if path.name.startswith(("hospitalInformation", "practitionerInformation")):
        continue
    row = process_bundle(path)
    if row:
        rows.append(row)

df = pd.DataFrame(rows).set_index("patient_id")

print(f"{len(df)} patients processed")
print(f"  MS patients: {df['has_ms'].sum()}")
print(f"  Patients with brain MRI: {(df['n_brain_mri_studies'] > 0).sum()}")
print(f"\nColumns: {list(df.columns)}")
print(f"\nSample (MS patients with MRI):")
ms_with_mri = df[df["has_ms"] & (df["n_brain_mri_studies"] > 0)]
print(ms_with_mri[["patient_name", "latest_diagnosis", "latest_diagnosis_date",
                     "ms_onset_date", "n_brain_mri_studies",
                     "first_brain_mri_date", "latest_brain_mri_date"]].to_string())

output_path = Path(__file__).parent.parent / "patient_mri_summary.csv"
df.to_csv(output_path, index=True)
print(f"\nSaved to {output_path}")
