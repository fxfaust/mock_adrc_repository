"""
Verify that every .dcm file in a directory shares the same DICOM metadata,
then print the metadata for the last file (as a representative of the series).

Usage:
    uv run scripts/dicom_metadata.py /path/to/series_directory
"""

import argparse
import sys
from pathlib import Path

import pydicom
from pydicom.dataset import Dataset
from pydicom.tag import Tag

# Tags that legitimately vary per slice/instance within a single series and
# are excluded from the cross-file consistency check.
PER_INSTANCE_TAGS = {
    Tag(0x0002, 0x0000),  # FileMetaInformationGroupLength
    Tag(0x0002, 0x0003),  # MediaStorageSOPInstanceUID
    Tag(0x0008, 0x0013),  # InstanceCreationTime
    Tag(0x0008, 0x0018),  # SOPInstanceUID
    Tag(0x0020, 0x0013),  # InstanceNumber
    Tag(0x0020, 0x0032),  # ImagePositionPatient
}


def read_dataset(path: Path) -> Dataset:
    return pydicom.dcmread(path, stop_before_pixels=True)


def dataset_fields(ds: Dataset) -> dict:
    fields = {
        elem.tag: (elem.keyword, str(elem.value))
        for elem in ds
        if elem.tag not in PER_INSTANCE_TAGS
    }
    fields.update({
        elem.tag: (elem.keyword, str(elem.value))
        for elem in ds.file_meta
        if elem.tag not in PER_INSTANCE_TAGS
    })
    return fields


def find_mismatches(baseline_path: Path, baseline: dict, path: Path, fields: dict) -> list[str]:
    mismatches = []
    for tag in sorted(set(baseline) | set(fields)):
        base_entry = baseline.get(tag)
        entry = fields.get(tag)
        if base_entry != entry:
            keyword = (entry or base_entry)[0]
            base_value = base_entry[1] if base_entry else "<missing>"
            value = entry[1] if entry else "<missing>"
            mismatches.append(
                f"  {tag} {keyword}: '{base_value}' ({baseline_path.name}) != '{value}' ({path.name})"
            )
    return mismatches


def print_dicom_metadata(path: Path, ds: Dataset) -> None:
    print(f"\n{'=' * 80}")
    print(f"File: {path.name}")
    print("=" * 80)
    print(ds)


def main() -> None:
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("directory", type=Path, help="Directory containing .dcm files from a DICOM series")
    args = parser.parse_args()

    if not args.directory.is_dir():
        print(f"Error: {args.directory} is not a directory", file=sys.stderr)
        sys.exit(1)

    dcm_files = sorted(args.directory.glob("*.dcm"))
    if not dcm_files:
        print(f"No .dcm files found in {args.directory}", file=sys.stderr)
        sys.exit(1)

    datasets = [(path, read_dataset(path)) for path in dcm_files]

    baseline_path, baseline_ds = datasets[0]
    baseline_fields = dataset_fields(baseline_ds)

    all_mismatches = []
    for path, ds in datasets[1:]:
        mismatches = find_mismatches(baseline_path, baseline_fields, path, dataset_fields(ds))
        all_mismatches.extend(mismatches)

    if all_mismatches:
        print(f"WARNING: metadata differs across {len(dcm_files)} .dcm file(s) in {args.directory}:")
        for mismatch in all_mismatches:
            print(mismatch)
    else:
        print(f"All {len(dcm_files)} .dcm file(s) have matching metadata.")

    last_path, last_ds = datasets[-1]
    print_dicom_metadata(last_path, last_ds)


if __name__ == "__main__":
    main()
