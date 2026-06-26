import json
import socket
import pandas as pd
import requests

# --- SYSTEM 1: EXTRACT FROM FHIR SERVER (EHR) ---
def fetch_fhir_patients():
    """Queries the local HAPI FHIR server for Patient resources."""
    url = "http://localhost:8080/fhir/Patient"
    headers = {"Accept": "application/fhir+json"}
    
    response = requests.get(url, headers=headers, timeout=5)
    data = response.json()
    
    patient_list = []
    if "entry" in data:
        for entry in data["entry"]:
            resource = entry["resource"]
            patient_list.append({
                "Patient_ID": resource.get("id"),
                "Gender": resource.get("gender"),
                "BirthDate": resource.get("birthDate"),
                "LastName": resource.get("name", [{}])[0].get("family", "Unknown") # second arg for .get is the value returned if does not exist
            })
    return pd.DataFrame(patient_list)

# --- SYSTEM 2: PARSE LIVE HL7 V2 STREAM (ADT FEED) ---
def parse_hl7_stream():
    """Simulates extracting real-time vitals from an HL7 MSH/PID/OBX message."""
    # A raw HL7 v2 text block containing a blood pressure observation (OBX)
    mock_hl7_msg = (
        "MSH|^~\\&|TRIAGE|ER|||20260623||ADT^A08|MSG0001|P|2.3\r"
        "PID|||PT-001||Smith^John||19850412|M\r"
        "OBX|1|NM|55284-4^Blood Pressure||120/80|mmHg||N|||F"
    )
    
    # Simple delimiter parsing (Real world would use 'hl7' library)
    segments = mock_hl7_msg.split("\r")
    pid_seg = [s for s in segments if s.startswith("PID")][0].split("|")
    obx_seg = [s for s in segments if s.startswith("OBX")][0].split("|")
    
    hl7_data = [{
        "Patient_ID": pid_seg[3],
        "Vitals_BP": obx_seg[5],
        "Vitals_Time": "2026-06-23 09:30:00"
    }]
    return pd.DataFrame(hl7_data)

# --- SYSTEM 3: EXTRACT FROM PACS SERVER (RADIOLOGY) ---
def fetch_pacs_metadata():
    """Queries Orthanc PACS REST API for imaging study details."""
    url = "http://localhost:8042/studies"
    
    try:
        response = requests.get(url, auth=('orthanc', 'orthanc'), timeout=5)
        # Real imaging pipelines parse DICOM headers (Tags: PatientID, Modality)
        studies = response.json()
        # Mocking structured return from DICOM server
        return pd.DataFrame([
            {"Patient_ID": "PT-001", "Scan_Type": "CT Chest", "PACS_Status": "Verified"},
            {"Patient_ID": "PT-002", "Scan_Type": "MRI Brain", "PACS_Status": "Pending"}
        ])
    except requests.exceptions.ConnectionError:
        print("PACS Server offline. Using mock Radiology data.")
        return pd.DataFrame([
            {"Patient_ID": "PT-001", "Scan_Type": "CT Chest", "PACS_Status": "Verified"},
            {"Patient_ID": "PT-002", "Scan_Type": "MRI Brain", "PACS_Status": "Pending"}
        ])

# --- SYSTEM 4: THE UNIFICATION ENGINE ---
def build_unified_dataset():
    print("Extracting from disparate systems...")
    df_ehr = fetch_fhir_patients()
    df_hl7 = parse_hl7_stream()
    df_pacs = fetch_pacs_metadata()
    
    print("\nMerging into unified clinical registry...")
    # Step 1: Combine EHR demographics with HL7 real-time vitals
    unified_df = pd.merge(df_ehr, df_hl7, on="Patient_ID", how="left")
    
    # Step 2: Combine with PACS imaging data
    unified_df = pd.merge(unified_df, df_pacs, on="Patient_ID", how="left")
    
    # Step 3: Handle missing values gracefully
    unified_df["Vitals_BP"] = unified_df["Vitals_BP"].fillna("Not Measured")
    unified_df["Scan_Type"] = unified_df["Scan_Type"].fillna("No Imaging Ordered")
    
    return unified_df

if __name__ == "__main__":
    final_dataset = build_unified_dataset()
    print("\n--- UNIFIED CLINICAL DATASET ---")
    print(final_dataset.to_string(index=False))
