"""
Copy and rewrite MRI DICOM files for each MS patient's imaging session.

For each MR ImagingStudy in the FHIR bundles, copies both source zips into
  mri_brain_scans/{patient_id}/{session_id}/
extracts them, and rewrites DICOM headers with patient- and study-level
metadata from the matching FHIR bundle.

Source zips:
  mri_brain_scans/example_mri_session/3D_T1.dicom.zip   -> extracts to 2/
  mri_brain_scans/example_mri_session/3D_FLAIR.dicom.zip -> extracts to 4/
"""

import json
import shutil
import zipfile
from datetime import datetime
from pathlib import Path

import pydicom
from pydicom.uid import generate_uid

FHIR_DIR = Path(__file__).parent.parent / "synthea-output" / "fhir"
MRI_OUT = Path(__file__).parent.parent / "mri_brain_scans"
SRC_SESSION = MRI_OUT / "example_mri_session"
T1_ZIP = SRC_SESSION / "3D_T1.dicom.zip"
FLAIR_ZIP = SRC_SESSION / "3D_FLAIR.dicom.zip"

MR_SOPClassUID = "1.2.840.10008.5.1.4.1.1.4"

SKIP_FILES = {"hospitalInformation1782861434807.json", "practitionerInformation1782861434807.json"}


def _extract_patient(resource: dict) -> dict:
    name_entry = resource.get("name", [{}])[0]
    given = " ".join(name_entry.get("given", []))
    family = name_entry.get("family", "")
    sex_map = {"male": "M", "female": "F", "other": "O", "unknown": ""}
    return {
        "id": resource["id"],
        "name": f"{family}^{given}",
        "birth_date": resource.get("birthDate", "").replace("-", ""),
        "sex": sex_map.get(resource.get("gender", ""), ""),
    }


def _is_mr_study(resource: dict) -> bool:
    return resource.get("resourceType") == "ImagingStudy" and any(
        s.get("modality", {}).get("code") == "MR" for s in resource.get("series", [])
    )


def _parse_study(resource: dict) -> dict:
    identifier = next(
        (i["value"].removeprefix("urn:oid:") for i in resource.get("identifier", [])
         if i.get("use") == "official"),
        generate_uid(),
    )
    started = resource.get("started", "")
    try:
        dt = datetime.fromisoformat(started)
        study_date = dt.strftime("%Y%m%d")
        study_time = dt.strftime("%H%M%S")
    except ValueError:
        study_date = study_time = ""

    series_list = resource.get("series", [])

    # Bundles generated before the module fix have 1 series with 2 instances.
    # Bundles after the fix have 2 series with 1 instance each.
    if len(series_list) >= 2:
        t1_series = next(
            (s for s in series_list if s.get("instance", [{}])[0].get("title") == "T1 Weighted Axial Brain"),
            series_list[0],
        )
        flair_series = next(
            (s for s in series_list if s.get("instance", [{}])[0].get("title") == "FLAIR Axial Brain"),
            series_list[1],
        )
        t1_series_uid = t1_series["uid"]
        flair_series_uid = flair_series["uid"]
        t1_instance_uid = t1_series["instance"][0]["uid"]
        flair_instance_uid = flair_series["instance"][0]["uid"]
    else:
        instances = series_list[0].get("instance", [])
        t1_inst = next((i for i in instances if i.get("title") == "T1 Weighted Axial Brain"), {})
        flair_inst = next((i for i in instances if i.get("title") == "FLAIR Axial Brain"), {})
        t1_instance_uid = t1_inst.get("uid", generate_uid())
        flair_instance_uid = flair_inst.get("uid", generate_uid())
        # Reuse instance UIDs as series UIDs for the fallback case
        t1_series_uid = t1_instance_uid
        flair_series_uid = flair_instance_uid

    return {
        "id": resource["id"],
        "study_instance_uid": identifier,
        "study_date": study_date,
        "study_time": study_time,
        "t1_series_uid": t1_series_uid,
        "flair_series_uid": flair_series_uid,
        "t1_instance_uid": t1_instance_uid,
        "flair_instance_uid": flair_instance_uid,
    }


def _patch_dicom(path: Path, patient: dict, study: dict, series_uid: str,
                 instance_uid: str, series_description: str, series_number: int) -> None:
    ds = pydicom.dcmread(str(path))
    stem = path.stem
    try:
        instance_number = int(stem) + 1
    except ValueError:
        instance_number = 1

    ds.PatientID = patient["id"]
    ds.PatientName = patient["name"]
    ds.PatientBirthDate = patient["birth_date"]
    ds.PatientSex = patient["sex"]
    ds.StudyInstanceUID = study["study_instance_uid"]
    ds.StudyDate = study["study_date"]
    ds.StudyTime = study["study_time"]
    ds.Modality = "MR"
    ds.BodyPartExamined = "BRAIN"
    ds.SOPClassUID = MR_SOPClassUID
    ds.SeriesInstanceUID = series_uid
    ds.SeriesDescription = series_description
    ds.SeriesNumber = series_number
    ds.SOPInstanceUID = f"{instance_uid}.{instance_number}"
    ds.InstanceNumber = instance_number

    ds.save_as(str(path), write_like_original=False)


def _process_session(patient: dict, study: dict, index: int, total: int) -> None:
    dest = MRI_OUT / patient["id"] / study["id"]
    dest.mkdir(parents=True, exist_ok=True)
    print(f"[{index}/{total}] {patient['id'][:8]}.../{study['id'][:8]}...")

    for zip_src in (T1_ZIP, FLAIR_ZIP):
        zip_dest = dest / zip_src.name
        shutil.copy2(zip_src, zip_dest)
        with zipfile.ZipFile(zip_dest) as zf:
            zf.extractall(dest)

    t1_files = sorted((dest / "2").glob("*.dcm"))
    for dcm_path in t1_files:
        _patch_dicom(dcm_path, patient, study,
                     series_uid=study["t1_series_uid"],
                     instance_uid=study["t1_instance_uid"],
                     series_description="T1 Weighted Axial Brain",
                     series_number=1)

    flair_files = sorted((dest / "4").glob("*.dcm"))
    for dcm_path in flair_files:
        _patch_dicom(dcm_path, patient, study,
                     series_uid=study["flair_series_uid"],
                     instance_uid=study["flair_instance_uid"],
                     series_description="FLAIR Axial Brain",
                     series_number=2)


def collect_sessions() -> list[tuple[dict, dict]]:
    sessions = []
    for path in sorted(FHIR_DIR.glob("*.json")):
        if path.name in SKIP_FILES:
            continue
        with open(path) as f:
            bundle = json.load(f)
        resources = [e["resource"] for e in bundle.get("entry", [])]
        patients = [r for r in resources if r.get("resourceType") == "Patient"]
        if not patients:
            continue
        patient = _extract_patient(patients[0])
        for r in resources:
            if _is_mr_study(r):
                sessions.append((patient, _parse_study(r)))
    return sessions


def main() -> None:
    sessions = collect_sessions()
    total = len(sessions)
    print(f"Found {total} MR session(s) across {len({p['id'] for p, _ in sessions})} patient(s).")
    for i, (patient, study) in enumerate(sessions, start=1):
        _process_session(patient, study, i, total)
    print("Done.")


if __name__ == "__main__":
    main()
