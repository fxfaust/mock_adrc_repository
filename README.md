## Project Purpose
This is an example project for Franklin's enrichment. It's purpose is to give Franklin practice in playing with different types of healthcare data sources and structuring different cron jon data pipelines to populate a mock redcap-style clinical research repository (PostgreSQL). The result is a mock, multi-modal dataset that mimicks the sort of dataset researchers might use in an actual healthcare environment to generate hypotheses and monitor trends in neurodegenerative disease. 

## Components
This project uses docker compose locally to orchestrate the following data sources and target database:
- Mock Redcap: target database with different tables mimicking flat REDCap instrument structure. PostgreSQL docker image.
- Neurological OLink Biomarker Data: MySQL docker image. 
- MRI/PACS: Orthanc docker image with some de-identified DICOM data.
- EHR/FHIR: Synthea image to generate mock health data (bundles of FHIR resources), and POST the bundles to HAPI FHIR

## Data Pipelines Approach
- Orchestration: Cron + Python scripts
- Retry logic: tenacity library (decorator-based)
- Logging: Python logging module with rotating file handlers
- All pipelines are one-way (read from source, write to mock repository — no writes back to sources)
- Everything runs as Docker Compose services on local

## Data Sources

### 1. Blood Biomarkers — MySQL (Olink Neurology Panel)
- Spin up a MySQL container as the source database
- Model after Olink Explore Neurology panel proteins (GFAP, NfL, MAPT, etc.)
- Schema:
subjects (subject_id, age, sex)

visits (visit_id, subject_id, visit_date, visit_number)

protein_results (result_id, visit_id, protein_name, uniprot_id, npx_value, qc_flag)
- Mock data generation rules:
  - NPX values log-normally distributed, ~log2 scale (-4 to 10), per-protein mean/SD priors
  - Use a block covariance matrix (by biological pathway) for correlated NPX values across proteins
  - AR(1) model for longitudinal consistency across visits per subject
  - ~5% of rows should have QC flags
  - Disease-state signal: case group should have offset means for key proteins (e.g. GFAP, NfL)
- Pipeline uses `mysql-connector-python`

### 2. MRI Scans — Orthanc PACS Server
- Spin up Orthanc (`orthancteam/orthanc`) as a Docker service
- DICOM port: 4242, REST API: 8042
- Real de-identified research MRI scans will be loaded manually
- De-identification: use `pydicom` to strip/replace PatientID, PatientName, PatientBirthDate etc., assign synthetic subject IDs matching other sources
- Pipeline extracts:
  - DICOM metadata (modality, acquisition date, sequence type, series description)
  - PNG of the middle axial slice from the T1 structural series
  - Build a series-selection heuristic to identify correct series from multi-sequence studies
- Use `pydicom` + `Pillow` for PNG export
- Push metadata fields + PNG file attachment to REDCap via API

### 3. EHR Data — HAPI FHIR Server + Synthea

> **Note on MRI scope (project-specific quirk):** In real clinical practice, brain MRI is standard of care for ALL dementia workups — Alzheimer's, Vascular Dementia, and MS-related cognitive decline. In this project, `ImagingStudy` FHIR resources are generated **only for MS patients** because the only de-identified DICOM scans available for Orthanc testing came from an MS cohort (T1 and FLAIR sequences only). Alzheimer's and Vascular Dementia patients have full EHR records (diagnoses, MMSE scores, medications, care plans) but no synthetic MRI references. This is **not** representative of real-world practice.


- Spin up HAPI FHIR (`hapiproject/hapi`) as a Docker service on port 8080
- Generate synthetic patients using Synthea via Docker Compose (run-once container pattern):
  - Output FHIR R4 bundles to a mounted volume
  - A init script POSTs bundles to HAPI FHIR on first run
- FHIR resources to extract: `Patient`, `Condition`, `MedicationRequest`, `Observation`, `Encounter`
- Use `requests` against the FHIR REST API (handle bundle pagination via `link.next`)
- Map FHIR resources to flat REDCap fields (this mapping logic is a key part of the pipeline)

## Repository Structure Goals
- Single `docker-compose.yml` defining all services: DONE
- Each pipeline as a standalone Python script
- Synthea output volume + FHIR bundle loader script committed to repo
- README documenting the full architecture