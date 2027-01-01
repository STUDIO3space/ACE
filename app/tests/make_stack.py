#!/usr/bin/env python3
# © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3.
"""The tests' own picture stacks. Made up here from simple shapes (a few ellipsoids and noise): no real scan, no real person.
    make_stack.py OUT_FOLDER      writes OUT_FOLDER/mr-series.zip (27 slices), OUT_FOLDER/pt-one.dcm, OUT_FOLDER/ct-series/ (DICOM folder)
Importable:  stack(kind, n) -> (volume int16 [x, y, z], spacing mm), write_series(folder, vol, spacing, **tags)"""
import os, sys, zipfile
import numpy as np
import pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, generate_uid, CTImageStorage, MRImageStorage


def stack(kind="MR", n=27, size=64):
    """a made-up body-like block: a soft-tissue ellipsoid with a bright tube and two dense blobs. Same numbers every time."""
    rng = np.random.default_rng(7)
    x, y, z = np.meshgrid(np.arange(size), np.arange(size), np.arange(n), indexing="ij")
    cx, cy, cz = size / 2, size / 2, n / 2
    body = ((x - cx) / (size * .42)) ** 2 + ((y - cy) / (size * .32)) ** 2 + ((z - cz) / (n * .6)) ** 2 < 1
    tube = (x - cx) ** 2 + (y - cy - 8) ** 2 < 25
    blob = ((x - cx - 12) ** 2 + (y - cy + 6) ** 2 + (z - cz) ** 2 < 30) | ((x - cx + 12) ** 2 + (y - cy + 6) ** 2 + (z - cz) ** 2 < 30)
    v = np.where(body, 300 if kind == "MR" else 40, 0) + np.where(tube, 400 if kind == "MR" else 60, 0) + np.where(blob, 200 if kind == "MR" else 700, 0)
    return (v + rng.normal(0, 8, v.shape)).astype(np.int16), (3.0, 3.0, 5.0)


def write_series(folder, vol, spacing, modality="MR", sex="M", age="070Y", weight=None, height=None, description="made-up test stack"):
    os.makedirs(folder, exist_ok=True)
    study, series, frame = generate_uid(), generate_uid(), generate_uid()
    sop = MRImageStorage if modality == "MR" else CTImageStorage
    paths = []
    for k in range(vol.shape[2]):
        ds = Dataset(); ds.file_meta = FileMetaDataset(); ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
        ds.file_meta.MediaStorageSOPClassUID = sop; ds.file_meta.MediaStorageSOPInstanceUID = generate_uid()
        ds.SOPClassUID, ds.SOPInstanceUID = sop, ds.file_meta.MediaStorageSOPInstanceUID
        ds.Modality, ds.StudyInstanceUID, ds.SeriesInstanceUID, ds.FrameOfReferenceUID = modality, study, series, frame
        ds.StudyDescription, ds.SeriesDescription, ds.StudyDate, ds.SeriesNumber, ds.InstanceNumber = description, description, "20200101", 2, k + 1
        ds.add_new(0x00100020, "LO", "MADE-UP-0001"); ds.add_new(0x00100010, "PN", "Made^Up")      # a made-up id and name: the test checks they never reach the output
        ds.PatientSex = sex; ds.PatientAge = age
        if weight: ds.PatientWeight = weight
        if height: ds.PatientSize = height
        ds.ImagePositionPatient = [0.0, 0.0, float(k * spacing[2])]
        ds.ImageOrientationPatient = [1, 0, 0, 0, 1, 0]
        ds.PixelSpacing = [spacing[1], spacing[0]]; ds.SliceThickness = spacing[2]; ds.Rows, ds.Columns = vol.shape[1], vol.shape[0]
        ds.SamplesPerPixel, ds.PhotometricInterpretation, ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 1, "MONOCHROME2", 16, 16, 15, 1
        ds.RescaleIntercept, ds.RescaleSlope = 0, 1; ds.WindowCenter, ds.WindowWidth = 300, 600
        ds.PixelData = np.ascontiguousarray(vol[:, :, k].T).tobytes()
        ds.is_little_endian, ds.is_implicit_VR = True, False
        p = os.path.join(folder, "IM%04d.dcm" % (k + 1)); ds.save_as(p, enforce_file_format=True); paths.append(p)
    return paths


def make_all(out):
    os.makedirs(out, exist_ok=True)
    vol, sp = stack("MR", 27)
    mr = write_series(os.path.join(out, "mr-series"), vol, sp, "MR", "M", "070Y", weight=90.718)
    with zipfile.ZipFile(os.path.join(out, "mr-series.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for p in mr: z.write(p, os.path.basename(p))
    one = write_series(os.path.join(out, "one"), stack("MR", 1)[0], sp, "MR", "F", "060Y", weight=65.0, height=1.6)
    os.replace(one[0], os.path.join(out, "pt-one.dcm"))
    vol, sp = stack("CT", 30)
    write_series(os.path.join(out, "ct-series"), vol, sp, "CT", "M", "060Y", description="made-up CT stack")
    return out


if __name__ == "__main__":
    print("wrote", make_all(sys.argv[1]))
