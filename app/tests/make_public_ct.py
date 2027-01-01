#!/usr/bin/env python3
# © 2026 Jamie Moshe Straz, AIA / Studio 3. License: see LICENSE. Patent pending.
"""Public example CT (TotalSegmentator repo, tests/reference_files/example_ct_sm.nii.gz, Apache-2.0, a small abdomen crop)
-> a folder of DICOM files with true places, so ACE reads it like a real study. Usage: make_public_ct.py OUT_FOLDER"""
import os, sys, numpy as np, nibabel as nib, pydicom
from pydicom.dataset import Dataset, FileMetaDataset
from pydicom.uid import ExplicitVRLittleEndian, generate_uid, CTImageStorage
HERE = os.path.dirname(os.path.abspath(__file__)); out = sys.argv[1]; os.makedirs(out, exist_ok=True)
img = nib.load(os.path.join(HERE, "data", "ct-example.nii.gz")); d = np.asarray(img.dataobj).astype(np.int16); A = img.affine
lps = np.diag([-1, -1, 1, 1.0]) @ A                                 # RAS -> LPS
study, series, frame = generate_uid(), generate_uid(), generate_uid()
r, c, n = lps[:3, 0] / np.linalg.norm(lps[:3, 0]), lps[:3, 1] / np.linalg.norm(lps[:3, 1]), lps[:3, 2]
ps = [float(np.linalg.norm(lps[:3, 1])), float(np.linalg.norm(lps[:3, 0]))]
for k in range(d.shape[2]):
    ds = Dataset(); ds.file_meta = FileMetaDataset(); ds.file_meta.TransferSyntaxUID = ExplicitVRLittleEndian
    ds.file_meta.MediaStorageSOPClassUID = CTImageStorage; ds.file_meta.MediaStorageSOPInstanceUID = generate_uid()
    ds.SOPClassUID, ds.SOPInstanceUID = CTImageStorage, ds.file_meta.MediaStorageSOPInstanceUID
    ds.Modality, ds.StudyInstanceUID, ds.SeriesInstanceUID, ds.FrameOfReferenceUID = "CT", study, series, frame
    ds.StudyDescription, ds.SeriesDescription, ds.StudyDate, ds.SeriesNumber, ds.InstanceNumber = "CT public example", "Abdomen public example", "20200101", 2, k + 1
    ds.PatientSex = "M"; ds.PatientAge = "060Y"
    ds.ImagePositionPatient = [float(x) for x in (lps @ np.array([0, 0, k, 1.0]))[:3]]
    ds.ImageOrientationPatient = [float(x) for x in list(r) + list(c)]
    ds.PixelSpacing = ps; ds.SliceThickness = float(np.linalg.norm(n)); ds.Rows, ds.Columns = d.shape[1], d.shape[0]
    ds.SamplesPerPixel, ds.PhotometricInterpretation, ds.BitsAllocated, ds.BitsStored, ds.HighBit, ds.PixelRepresentation = 1, "MONOCHROME2", 16, 16, 15, 1
    ds.RescaleIntercept, ds.RescaleSlope = 0, 1; ds.WindowCenter, ds.WindowWidth = 40, 400
    ds.PixelData = np.ascontiguousarray(d[:, :, k].T).tobytes()
    ds.is_little_endian, ds.is_implicit_VR = True, False
    ds.save_as(os.path.join(out, "IM%04d.dcm" % (k + 1)), enforce_file_format=True)
print("wrote", d.shape[2], "slices to", out)
