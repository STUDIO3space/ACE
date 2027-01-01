# STANDARDS: public healthy-anatomy datasets, atlases and body models for ACE

Date read: 2026-12-26. Newest first. Full columns (name, year, body part, people, ages/sex, scan type, format, license, access, size, address, date read, ACE use) are in `standards.tsv`; this file is the readable view.
Rows: 164 (45 new datasets, 33 new atlases/body models, 86 from the earlier MRI surveys of 2026-12-26: spine datasets, atlases, norms).

## How to read "ACE use"
- **ship**: licence looks permissive (CC0, CC BY, MIT, Apache); ACE may bundle with attribution. Check the licence text before bundling.
- **user fetches**: licence unclear, account or agreement needed, or a no-redistribution term. ACE links to it; the user downloads it alone.
- **NONCOMMERCIAL**: licence forbids commercial use (SMPL family, MoBL-ARMS, CC BY-NC ...). Never bundle.

## Not done / limits
- Not complete: the set is what searches and official pages could confirm. Rows marked `unconfirmed` or "unknown" could not be read from an official page (404, 403, bot check, or no counts). Not reached: DeepLesion, IMAGEN, Rotterdam Scan, LIFE, NHANES DXA, SALD, NIH pediatric MRI study, ABIDE II, Harvard-Oxford, JHU, HCP1065, Open3DHuman, SpineWeb, OAI shape models, Vasavada neck / lumbar OpenSim models.
- Healthy whole-body CT: only Pancreas-CT (17 healthy donors of 80) and Healthy-Total-Body-CTs (30 healthy adults; CT images under NIH Controlled Data Access, not open) were confirmed.
- Earlier-survey rows keep their counts in the notes column (people, ages not split out).
- Nothing downloaded, no account made, no agreement accepted.

## Table

| # | Name | Year | Body part | Licence | Access | ACE use | Confidence | Address |
|---|---|---|---|---|---|---|---|---|
| 1 | Merlin Plus (masks for Stanford Merlin abdominal CT) | 2026 | abdomen/pelvis CT 44 organs + 1,193 tumour masks | other; commercial use not allowed | account/agreement (CT from Stanford AIMI site; masks HF) | NONCOMMERCIAL | confirmed-from-official-p | https://huggingface.co/datasets/AbdomenAtlas/MerlinPlus |
| 2 | In vivo validation dataset for dynamic volumetric MRI (thigh/lower leg muscle) | 2026 | thigh/knee muscles | CC BY 4.0 | open | ship | confirmed-from-official-p | https://zenodo.org/records/18459637 |
| 3 | AABC (Aging Adult Brain Connectome; HCP-Aging follow-on) Release 2 | 2026 | brain | AABC Data Use Terms | account (BALSA registration + DUT; academic/non-profit/gov email) | user fetches | confirmed-from-official-p | https://www.humanconnectome.org/study/hcp-lifespan-aging |
| 4 | Queensland Twin IMaging (QTIM) OpenNeuro ds004169 | 2026 (v1.0.8 2026-07-28) | brain | CC0 | open | ship | confirmed-from-official-p | https://openneuro.org/datasets/ds004169 |
| 5 | TotalSegmentator MRI dataset (v3.0.0) | 2026 | spine MRI | CC-BY-4.0 | open | ship | checked by earlier job | https://zenodo.org/records/22688334 |
| 6 | Whole Spine (OpenNeuro ds005616) | 2026 | spine MRI | CC0 | open | ship | checked by earlier job | https://openneuro.org/datasets/ds005616 |
| 7 | Lumbar Spine 3D Axial AISSLab (Mendeley wjxkrkxhb8) | 2026 | spine MRI | CC BY 4.0 | open | ship | checked by earlier job | https://data.mendeley.com/datasets/wjxkrkxhb8/1 |
| 8 | LSS MRI AISSLab sagittal (Mendeley rgb77xm3jf) | 2026 | spine MRI | CC BY 4.0 on Mendeley but text says scientific, noncommercial use | open | NONCOMMERCIAL | checked by earlier job | https://data.mendeley.com/datasets/rgb77xm3jf/4 ; GitHub AISSLab2025/LSS-MRI-AISSLab-Dataset |
| 9 | Disc Herniation Classification (Figshare 32113642) | 2026 | spine MRI | none stated | open | user fetches | checked by earlier job | https://doi.org/10.6084/m9.figshare.32113642 |
| 10 | Cervical spine 0.55T SPACE vs TSE (Figshare 31939440) | 2026 | spine MRI | none stated on record | open | user fetches | checked by earlier job | https://figshare.com/articles/dataset/31939440 |
| 11 | Neck muscle Dixon segmentation (kennethaweberii/Neck_Muscle_Segmentation) | 2026 | neck | GPL-3.0 | open | user fetches | checked by earlier job | https://github.com/kennethaweberii/Neck_Muscle_Segmentation |
| 12 | Thigh MRI segmentation results (Zenodo 21840980) | 2026 | muscle MRI | CC-BY-4.0 | open | ship | checked by earlier job | https://zenodo.org/records/21840980 |
| 13 | MuscleMap | 2026 | muscle MRI | MIT | open | ship | checked by earlier job | https://github.com/MuscleMap/MuscleMap |
| 14 | Spinal Cord Toolbox (carries PAM50 and atlases) | 2026 | template | LGPL-3.0 | open | user fetches | checked by earlier job | https://spinalcordtoolbox.com |
| 15 | MuscleMap abdomen template | 2026 | template | CC BY 4.0 | open | ship | checked by earlier job | https://zenodo.org/records/20043148 |
| 16 | Cervical Spinal Cord Morphometry Charts (Zenodo) | 2026 | normal values | CC BY 4.0 | open | ship | checked by earlier job | https://zenodo.org/records/22035817 |
| 17 | Healthy cord morphometry database in PAM50 space (Valosek) | 2026 | normal values | CC0 (Zenodo); MIT (code repository) | open | ship | checked by earlier job | https://zenodo.org/records/10002180 |
| 18 | Z-Anatomy 3D atlas | 2026 | anatomy atlas | CC BY-SA 4.0 | open | user fetches | checked by earlier job | https://www.z-anatomy.com |
| 19 | AbdomenAtlas 3.0 Mini (RadGPT) | 2025 | abdomen/pelvis CT (18 organs, vessels, tumours) | CC BY-NC-SA 4.0 | open (no gate described) | NONCOMMERCIAL | confirmed-from-official-p | https://huggingface.co/datasets/AbdomenAtlas/AbdomenAtlas3.0Mini |
| 20 | CADS (Comprehensive Anatomical Dataset and Segmentation, whole-body CT) | 2025 (Nat Commun 2026) | whole body CT head to knee, 167 structures | mixed per-source (CC BY 4.0 to CC BY-NC-SA 4.0 plus custom); paper CC BY 4.0 | agreement (must accept terms on HF) | NONCOMMERCIAL | confirmed-from-official-p | https://huggingface.co/datasets/mrmrx/CADS-dataset (community copy; official repo link not opened) |
| 21 | NIMH Healthy Research Volunteer Dataset (OpenNeuro ds005752) | 2025 (v2.1.0 2025-02-18) | brain | CC0 | open | ship | confirmed-from-official-p | https://openneuro.org/datasets/ds005752 |
| 22 | Dallas Lifespan Brain Study (OpenNeuro ds004856) | 2025 (v1.3.0 2025-07-10) | brain | CC0 | open | ship | confirmed-from-official-p | https://openneuro.org/datasets/ds004856 |
| 23 | Paired 64mT and 3T Brain MRI of healthy subjects | 2025 | brain | MIT | open | ship | confirmed-from-official-p | https://zenodo.org/records/15374450 |
| 24 | ABCD Study (release 7.0) | 2025 | brain | NBDC/NDA data use certification | application (DUC + training; NDA no longer accepts new requests) | user fetches | confirmed-from-official-p | https://abcdstudy.org/scientists/data-sharing/ |
| 25 | LSpineSMRI (Mendeley kr8ttxsbb8) | 2025 | spine MRI | CC BY-NC-ND 4.0 | open | NONCOMMERCIAL | checked by earlier job | https://data.mendeley.com/datasets/kr8ttxsbb8/2 |
| 26 | Brain and spinal cord multi-shell diffusion (Zenodo 15512428) | 2025 | spine MRI | CC-BY-4.0 | open | ship | checked by earlier job | https://zenodo.org/records/15512428 |
| 27 | OpenNeuro ds006729 Neuromuscular Signature Pilot | 2025 | muscle MRI | CC0 | open | ship | checked by earlier job | https://openneuro.org/datasets/ds006729 |
| 28 | PAM50 template | 2025 | template | no licence file in the data repository (SCT code is LGPL-3.0) | open | user fetches | checked by earlier job | https://github.com/spinalcordtoolbox/PAM50/releases/download/r20250730/PAM50-r20250730.zip |
| 29 | model-spinal-rootlets (rootlet segmentation and spinal levels) | 2025 | template | MIT | open | ship | checked by earlier job | https://github.com/ivadomed/model-spinal-rootlets |
| 30 | spine-generic multi-subject dataset (source of cord norms) | 2025 | normal values | CC BY 4.0 | open | ship | checked by earlier job | https://github.com/spine-generic/data-multi-subject |
| 31 | dHCP (Developing Human Connectome Project) 4th release | 2024 (May) | fetal and neonatal brain | not stated on page read | open/application unknown (see release notes) | user fetches | confirmed-from-official-p | https://biomedia.github.io/dHCP-release-notes/ |
| 32 | CT-RATE | 2024 | chest CT | CC BY-NC-SA 4.0 | agreement (accept terms on HF) | NONCOMMERCIAL | confirmed-from-official-p | https://huggingface.co/datasets/ibrahimhamamci/CT-RATE |
| 33 | AAL3 v2 atlas (GIN) | 2024 (v2 5 Apr 2024) | brain | GNU GPL (stated in readme for AAL3v2; AAL1/AAL2 terms not stated) | open | user fetches | confirmed-from-official-p | https://www.gin.cnrs.fr/en/tools/aal/ |
| 34 | Instrumented spinal cord T1/T2 MAVRIC SL (Mendeley sjpx7md7cf) | 2024 | spine MRI | CC BY 4.0 | open | ship | checked by earlier job | https://data.mendeley.com/datasets/sjpx7md7cf/1 |
| 35 | RSNA 2024 Lumbar Spine Degenerative Classification | 2024 | spine MRI | unknown, competition rules; could not read the page without an account | agreement/account | user fetches | checked by earlier job | (address no longer answers, 2026-12-29) |
| 36 | JCM 2024: lumbar paraspinal size and T2 signal by age and sex | 2024 | normal values | CC BY 4.0 | open | ship | checked by earlier job | https://oa-fund.ub.uni-muenchen.de/id/eprint/1394/ |
| 37 | Healthy-Total-Body-CTs (TCIA; DOI 10.7937/NC7Z-4F76) | 2023 (v3 2026-09-23) | whole body (brain to feet) | Segmentations + clinical data CC BY 4.0; images under NIH Controlled Data Access Policy | open for segmentations; images via TCIA Data Retriever (NIH controlled-access policy) | user fetches | confirmed-from-official-p | https://www.cancerimagingarchive.net/collection/healthy-total-body-cts/ |
| 38 | TotalSegmentator CT dataset v2 (117 structures) | 2023 | whole body CT | CC BY 4.0 | open | ship | confirmed-from-official-p | https://zenodo.org/records/10047292 |
| 39 | MRI of 3-12 y children and adults viewing a film (OpenNeuro ds000228) | 2023 (v1.1.1) | brain | CC0 | open | ship | confirmed-from-official-p | https://openneuro.org/datasets/ds000228 |
| 40 | HCP Lifespan Development (HCP-D) | 2023 (Release 2.0) | brain | NDA data use terms | application (NIH NDA) | user fetches | unconfirmed | https://www.humanconnectome.org/study/hcp-lifespan-development |
| 41 | SPIDER lumbar | 2023 | spine MRI | CC-BY-4.0 (Zenodo record) | open | ship | checked by earlier job | https://zenodo.org/records/10159290 |
| 42 | fastMRI (knee, brain; prostate extension) | 2023 | spine MRI | code MIT; data under NYU data use agreement (agreement itself not read) | agreement/account | ship | checked by earlier job | https://fastmri.med.nyu.edu/ ; https://github.com/facebookresearch/fastMRI |
| 43 | neuropoly/template (PAM50 construction code) | 2023 | template | MIT | open | ship | checked by earlier job | https://github.com/neuropoly/template |
| 44 | Digital 3D brain arterial territories atlas (Liu) | 2023 | vessel atlas | CC BY-SA 4.0 (GitHub README) | open | user fetches | checked by earlier job | https://github.com/Chin-Fu-Liu/Arterial_Atlas |
| 45 | MRIMaster cross-sectional anatomy and protocols | 2023 | anatomy atlas | all rights reserved; paid offline app | open | user fetches | checked by earlier job | https://mrimaster.com |
| 46 | AMOS (500 CT + 100 MRI abdominal) | 2022 | abdomen CT/MRI 15 organs | CC BY 4.0 | open | ship | confirmed-from-official-p | https://zenodo.org/records/7262581 |
| 47 | WORD (Whole abdominal ORgan Dataset) | 2022 | abdomen CT | GPL v3.0 | application (Google Drive / Baidu; notice says permission requirement removed) | user fetches | confirmed-from-official-p | https://github.com/HiLab-git/WORD |
| 48 | Neurocognitive aging data release (OpenNeuro ds003592) | 2022 | brain | CC0 | open | ship | confirmed-from-official-p | https://openneuro.org/datasets/ds003592 |
| 49 | Structural T1 of 136 young healthy adults (OpenNeuro ds003826) | 2022 | brain | CC0 | open | ship | confirmed-from-official-p | https://openneuro.org/datasets/ds003826 |
| 50 | Medical Segmentation Decathlon | 2022 | brain liver heart prostate pancreas etc. CT/MRI | CC BY-SA 4.0 (from memory) | open | NONCOMMERCIAL | unconfirmed | (address no longer answers, 2026-12-29) |
| 51 | Brain-CHART lifespan brain charts | 2022 | brain | unknown | open (charts/app) | user fetches | unconfirmed | https://brainchart.shinyapps.io/brainchart/ |
| 52 | HRA 3D Reference Object Library v1.2 (HuBMAP CCF) | 2022 (v1.2, June 2022; v1.0 Mar 2021) | whole body organs (24 organ types + all-organs united) | CC BY 4.0 (stated: all CCF 3D reference objects) | open | ship | confirmed-from-official-p | https://hubmapconsortium.github.io/ccf/pages/ccf-3d-reference-library.html ; github.com/hubmapconsortium/ccf-r |
| 53 | TemplateFlow archive | 2022 (TemplateFlow 2.0 adds per-template licence) | brain (30 templates) | per-template licence (summary page links Licenses reference); not uniform | open | user fetches | confirmed-from-official-p | https://www.templateflow.org/ |
| 54 | Other RSNA challenges (2022 cervical spine fracture, 2023 abdominal trauma) | 2022 | spine MRI | unknown | agreement/account | user fetches | checked by earlier job | (address no longer answers, 2026-12-29) |
| 55 | Zenodo AMOS, PI-CAI, SynthRAD, PROMISE12, Prostate158, ISLES, BraTS | 2022 | general | CC-BY-4.0 / CC-BY-NC (PI-CAI, SynthRAD, ISLES24) | open | ship | checked by earlier job | https://zenodo.org (records 7262581, 6624726, 7260705, 8026660, 6481141, 7960856, 15094823) |
| 56 | FLARE21/22/23/24 challenges | 2021-2024 | abdomen CT (and MRI task in 2024) | not stated | account (grand-challenge/Codabench) | user fetches | confirmed-from-official-p | https://github.com/JunMa11/FLARE |
| 57 | OpenKnee (SimTK) | 2021 | knee | CC BY 4.0 | open (SimTK Data Share) | ship | confirmed-from-official-p | https://simtk.org/projects/openknee |
| 58 | AOMIC-ID1000 (OpenNeuro ds003097) | 2021 | brain | CC0 | open | ship | confirmed-from-official-p | https://openneuro.org/datasets/ds003097 |
| 59 | SKM-TEA (Stanford knee MRI) | 2021 | knee | unknown | agreement (Stanford AIMI) | NONCOMMERCIAL | unconfirmed | https://stanfordaimi.azurewebsites.net |
| 60 | MoBL-ARMS upper extremity model (SimTK project 657) | unknown (updated 9 Aug 2021) | upper limb | Creative Commons ANC (noncommercial) Use Agreement | open (registration not stated) | NONCOMMERCIAL | confirmed-from-official-p | https://simtk.org/projects/upexdyn |
| 61 | Lumbar mid-sagittal composite (Mendeley k3b363f3vz) | 2021 | spine MRI | CC BY 4.0 | open | ship | checked by earlier job | https://data.mendeley.com/datasets/k3b363f3vz/2 |
| 62 | VerSe 2019/2020 | 2021 | spine MRI | MIT for repository; data licence CC-BY-SA per project, not re-read | open | ship | checked by earlier job | https://github.com/anjany/verse |
| 63 | AOMIC-PIOP1 (OpenNeuro ds002785) | 2020 | brain | CC0 | open | ship | confirmed-from-official-p | https://openneuro.org/datasets/ds002785 |
| 64 | AOMIC-PIOP2 (OpenNeuro ds002790) | 2020 | brain | CC0 | open | ship | confirmed-from-official-p | https://openneuro.org/datasets/ds002790 |
| 65 | MPI-Leipzig Mind-Brain-Body (LEMON; OpenNeuro ds000221) | 2020 | brain | CC0 | open | ship | confirmed-from-official-p | https://openneuro.org/datasets/ds000221 |
| 66 | ICRP Publication 143 paediatric reference phantoms | 2020 | whole body (voxel) | 'freely available as electronic download' (no licence name stated) | open | user fetches | confirmed-from-official-p | https://www.icrp.org/publication.asp?id=ICRP%20Publication%20143 |
| 67 | Spine Generic multi-subject | 2020 | spine MRI | CC-BY-4.0 | open | ship | checked by earlier job | https://zenodo.org/records/4299140 and https://github.com/spine-generic/data-multi-subject |
| 68 | Multivariate MRI templates and myelin atlases of brain and cord (Dvorak) | 2020 | template | CC BY 4.0 | open | ship | checked by earlier job | https://zenodo.org/records/4157768 |
| 69 | TUM 2020: neck muscle fat fraction by age and sex (water-fat MRI) | 2020 | normal values | no open licence recorded | open | user fetches | checked by earlier job | https://portal.fis.tum.de/en/publications/age-and-gender-related-variations-of-cervical-muscle-composition-/ |
| 70 | OASIS-3 (longitudinal multimodal) | 2019 | brain | OASIS Data Use Agreement (July 2025 version); non-commercial | application (NITRC-IR after staff review) | NONCOMMERCIAL | confirmed-from-official-p | https://sites.wustl.edu/oasisbrains/ |
| 71 | CT-ORG (TCIA) | 2019 (updated 2020-01-09) | whole body CT: lungs bones liver kidneys bladder brain | CC BY 3.0 | open | ship | confirmed-from-official-p | https://www.cancerimagingarchive.net/collection/ct-org/ |
| 72 | Lumbar Spine MRI Dataset (Sudirman, Mendeley k57fr854j2) | 2019 | spine MRI | CC BY 4.0 | open | ship | checked by earlier job | https://data.mendeley.com/datasets/k57fr854j2/2 |
| 73 | CHAOS challenge | 2019 | spine MRI | CC-BY-NC-SA-4.0 | open | NONCOMMERCIAL | checked by earlier job | https://zenodo.org/records/3431873 |
| 74 | PLOS ONE 2019 cervical canal reference intervals | 2019 | normal values | CC BY 4.0 | open | ship | checked by earlier job | https://pmc.ncbi.nlm.nih.gov/articles/PMC6764695/ |
| 75 | MyoSegmenTUM lumbar muscle and vertebra water-fat data | 2019 | muscle and nerve atlas | paper CC BY 4.0; data licence not confirmed | agreement/account | ship | checked by earlier job | https://bmcmusculoskeletdisord.biomedcentral.com/articles/10.1186/s12891-019-2528-x |
| 76 | Statistical atlas of cerebral arteries (Mouches and Forkert) | 2019 | vessel atlas | paper CC BY 4.0; data licence not read | open | ship | checked by earlier job | https://www.ucalgary.ca/labs/miplab/downloads |
| 77 | Stanford MRNet (knee MRI) | 2018 | knee | not stated; terms on Stanford AIMI/Redivis | agreement (AIMI site) | NONCOMMERCIAL | confirmed-from-official-p | https://stanfordmlgroup.github.io/competitions/mrnet/ |
| 78 | Calgary-Campinas CC-359 | 2018 | brain | not stated; cite Souza 2018 NeuroImage | open (download page not opened) | user fetches | confirmed-from-official-p | https://www.ccdataset.com/ |
| 79 | Schaefer 2018 local-global parcellation | 2018 | brain cortex | not stated on page read; check CBIG repository license | open | user fetches | confirmed-from-official-p | https://github.com/ThomasYeoLab/CBIG/tree/master/stable_projects/brain_parcellation/Schaefer2018_LocalGlobal |
| 80 | OpenNeuro spinal cord set (24 more datasets) | 2018 | spine MRI | CC0 for all listed (ds000138 PDDL; ds001839 none) | open | ship | checked by earlier job | https://openneuro.org (each by id) |
| 81 | Zenodo muscle disease tables (4990891, 4979515, 4964558, 4104578) | 2018 | muscle MRI | CC0 | open | ship | checked by earlier job | https://zenodo.org/records/4990891 etc. |
| 82 | Population-averaged lumbar paraspinal muscle atlases (Xiao) | 2018 | muscle and nerve atlas | closed (paper) | agreement/account | user fetches | checked by earlier job | https://link.springer.com/article/10.1007/s00586-018-5704-z |
| 83 | Whole-brain artery and vein probability maps (Bernier) | 2018 | vessel atlas | no open licence recorded | open | user fetches | checked by earlier job | https://pmc.ncbi.nlm.nih.gov/articles/PMC6866388/ |
| 84 | Human Connectome Project Young Adult (1200 Subjects) | 2017 | brain | HCP Data Use Terms | account/agreement (open-access and restricted tiers) | user fetches | confirmed-from-official-p | https://www.humanconnectome.org/study/hcp-young-adult/document/1200-subjects-data-release |
| 85 | ACDC and M&Ms cardiac cine MRI | 2017/2020 | heart | unknown | account | user fetches | unconfirmed | https://www.ub.edu/mnms/ |
| 86 | HCP S1200 release (incl. HCP-MMP1.0 parcellation reference) | 2017 (S1200) | brain | HCP Data Use Terms (open access vs restricted) | account (ConnectomeDB, accept terms) | user fetches | confirmed-from-official-p | https://www.humanconnectome.org/study/hcp-young-adult/document/1200-subjects-data-release |
| 87 | Tissue probability atlas of brain and cervical cord (SPM, Blaiotta) | 2017 | template | CC BY-NC-SA 4.0 | open | NONCOMMERCIAL | checked by earlier job | https://www.fil.ion.ucl.ac.uk/spm/toolbox/TPM/ |
| 88 | Pancreas-CT (TCIA; NIH Clinical Center) | 2016 (v2 2020-09-10) | abdomen CT | CC BY 3.0 | open | ship | confirmed-from-official-p | https://www.cancerimagingarchive.net/collection/pancreas-ct/ |
| 89 | OpenSim Rajagopal full-body musculoskeletal model (SimTK) | 2016 (paper); project updated 3 Dec 2020 | whole body musculoskeletal | MIT Use Agreement (stated for both packages) | open (SimTK download; registration not stated) | ship | confirmed-from-official-p | https://simtk.org/projects/full_body |
| 90 | Spinal segment atlas of cord cross sections (Frostell) | 2016 | template | CC BY 4.0 | open | ship | checked by earlier job | https://www.frontiersin.org/articles/10.3389/fneur.2016.00238/full |
| 91 | MRI atlas of the cervical spine musculature (Au 2016) | 2016 | muscle and nerve atlas | closed | open | user fetches | checked by earlier job | https://researchportalplus.anu.edu.au/en/publications/magnetic-resonance-imaging-atlas-of-the-cervical-spine-m |
| 92 | Probabilistic atlas of major cerebral arteries (Dunas) | 2016 | vessel atlas | CC BY 4.0 (paper) | open | ship | checked by earlier job | https://pmc.ncbi.nlm.nih.gov/articles/PMC5306162/ |
| 93 | SPL Knee Atlas (MRI) | 2016 | anatomy atlas | 3D Slicer License | open | user fetches | checked by earlier job | https://openanatomy.org/atlas-pages/atlas-spl-knee.html |
| 94 | BTCV (Beyond the Cranial Vault multi-atlas abdomen) | 2015 | abdomen CT 13 organs | unknown | account (Synapse) | user fetches | unconfirmed | https://www.synapse.org/Synapse:syn3193805 |
| 95 | SMPL body model | 2015 (paper); site (c) 2024 | whole body surface (mesh) | Non-commercial research/education/artistic only; no commercial use; no redistribution/subl | account (register, accept licence) | NONCOMMERCIAL | confirmed-from-official-p | https://smpl.is.tue.mpg.de/modellicense.html |
| 96 | Public sample MRI heads (Zenodo 16956, 45080 whole-body radial, 16747) | 2015 | general | CC-BY-SA-4.0 / CC0 | open | ship | checked by earlier job | https://zenodo.org/records/16956 ; /45080 |
| 97 | Spinal cord white matter atlas (Levy) | 2015 | template | data ships inside PAM50; paper has no open licence recorded | open | user fetches | checked by earlier job | https://doi.org/10.1016/j.neuroimage.2015.06.040 |
| 98 | Nakashima 2015: cervical disc bulging in 1211 people without symptoms | 2015 | normal values | no open licence recorded | open | user fetches | checked by earlier job | https://doi.org/10.1097/BRS.0000000000000775 |
| 99 | Cam-CAN | 2014 | brain | data use agreement; non-commercial; no open download | application (supervisor applies; many rejected) | NONCOMMERCIAL | confirmed-from-official-p | https://opendata.mrc-cbu.cam.ac.uk/projects/camcan/ |
| 100 | MNI-Poly-AMU template | 2014 | template | CC BY-NC-ND (paper) | open | NONCOMMERCIAL | checked by earlier job | https://doi.org/10.1016/j.neuroimage.2014.08.057 |
| 101 | Ulbrich 2014: cervical cord and canal by level, sex, height | 2014 | normal values | no open licence recorded | open | user fetches | checked by earlier job | https://pubs.rsna.org/doi/10.1148/radiol.13120370 |
| 102 | Brinjikji 2015: spine degeneration findings in people without pain, by age | 2014 | normal values | no open licence recorded | open | user fetches | checked by earlier job | https://www.ajnr.org/content/36/4/811 |
| 103 | Allen Human Brain Atlas | 2013 (microarray normalization, March 2013) | brain | terms of use not stated on pages read | open | user fetches | confirmed-from-official-p | https://human.brain-map.org/static/download |
| 104 | BigBrain | 2013 | brain | unknown | unknown | user fetches | unconfirmed | (address no longer answers, 2026-12-29) |
| 105 | ABIDE I (typical controls) | 2012 | brain | CC BY-NC-SA 3.0 | account (NITRC + 1000 FCP/INDI registration) | NONCOMMERCIAL | confirmed-from-official-p | https://fcon_1000.projects.nitrc.org/indi/abide/abide_I.html |
| 106 | NKI-Rockland Sample (enhanced) | 2012 | brain | not stated | open (quarterly open sharing per page; now rocklandsample.org) | user fetches | confirmed-from-official-p | https://fcon_1000.projects.nitrc.org/indi/enhanced/ |
| 107 | Kato 2012: cervical canal and cord by age, 1211 people | 2012 | normal values | no open licence recorded | open | user fetches | checked by earlier job | https://pmc.ncbi.nlm.nih.gov/articles/PMC3535246/ |
| 108 | Neonatal brain atlases (Imperial: Murgasova, Serag, Gousias, Makropoulos) | 2011-2015 | brain neonate | not stated on page | unknown | user fetches | confirmed-from-official-p | https://brain-development.org/brain-atlases/neonatal-brain-atlases/ |
| 109 | ICRP Publication 110 adult reference phantoms | 2009 | whole body (voxel) | not stated on page | open (supplemental) / paid (printed CD-ROM) | user fetches | confirmed-from-official-p | https://www.icrp.org/publication.asp?id=ICRP%20Publication%20110 |
| 110 | ICBM 152 nonlinear 2009a/b/c templates (MNI/McGill) | 2009 | brain | McGill/MNI copyright notice: use, copy, modify, distribute for any purpose without fee, ke | open | ship | confirmed-from-official-p | https://www.bic.mni.mcgill.ca/ServicesAtlases/ICBM152NLin2009 |
| 111 | IXI dataset | 2007 | brain | CC BY-SA 3.0 | open | ship | unconfirmed | https://brain-development.org/ixi-dataset/ |
| 112 | OASIS-1/OASIS-2 (see OASIS-3 row) | 2007/2010 | brain | OASIS Data Use Agreement | application (NITRC-IR) | NONCOMMERCIAL | confirmed-from-official-p | https://sites.wustl.edu/oasisbrains/ |
| 113 | FreitasRad MRI anatomy | 2005 | anatomy atlas | all rights reserved, educational use | open | user fetches | checked by earlier job | https://freitasrad.net |
| 114 | ADNI (cognitively normal group) | 2004 | brain | ADNI Data Use Agreement | application (LONI IDA; reviewed about 2 weeks) | NONCOMMERCIAL | confirmed-from-official-p | https://adni.loni.usc.edu/data-samples/adni-data/ |
| 115 | Hammers adult brain atlases (Imperial) | 2003 onward (year not on page) | brain | not stated on page | unknown | user fetches | confirmed-from-official-p | https://brain-development.org/brain-atlases/adult-brain-atlases/ |
| 116 | NIH 3D | over 12000 assets (page) | various bioscience models | per-model; site Terms & Conditions at /terms not read | open | user fetches | confirmed-from-official-p | https://3d.nih.gov/ |
| 117 | NHANES (CDC) | 1999 onward continuous | whole body survey data | CDC Data User Agreement (limited-access data separate) | open (public use files) | user fetches | confirmed-from-official-p | https://wwwn.cdc.gov/nchs/nhanes/default.aspx |
| 118 | Healthy Brain Network (Child Mind Institute) | unknown | brain | not stated | application/unknown | user fetches | unconfirmed | https://childmind.org/science/global-open-science/healthy-brain-network/ |
| 119 | Generation R Study (young-adult MRI visit) | unknown | brain/body | unknown | application | user fetches | unconfirmed | https://www.generationr.nl/researchers/ |
| 120 | MNI152 / ICBM atlas index (NIST MNI) | unknown | brain | unknown | unknown | user fetches | unconfirmed | (address no longer answers, 2026-12-29) |
| 121 | Fetal brain atlas (Serag, Imperial/KCL) | unknown | brain fetal | unknown | unknown | user fetches | confirmed-from-official-p | https://brain-development.org/brain-atlases/fetal-brain-atlases/ |
| 122 | Developing Human Connectome Project (dHCP) data release | 4th release (year not on page) | brain neonate and fetal | not stated; site says public domain info, no PHI | unknown | user fetches | confirmed-from-official-p | https://biomedia.github.io/dHCP-release-notes/ |
| 123 | SMPL-X body model | unknown | whole body + hands + face (mesh) | Non-commercial scientific research, education, artistic only; incorporation in commercial  | account (accept licence) | NONCOMMERCIAL | confirmed-from-official-p | https://smpl-x.is.tue.mpg.de/modellicense.html |
| 124 | STAR body model | unknown | whole body (mesh) | Non-commercial only; no redistribution, no reverse engineering, no training commercial mod | account (accept licence) | NONCOMMERCIAL | confirmed-from-official-p | https://star.is.tue.mpg.de/license.html |
| 125 | MANO hand model | unknown | hand (mesh) | Non-commercial research/education/artistic only; commercial prohibited; commercial licence | account (accept licence) | NONCOMMERCIAL | confirmed-from-official-p | https://mano.is.tue.mpg.de/license.html |
| 126 | OpenSim models repository (opensim-org/opensim-models) | unknown | musculoskeletal | not stated on page read (check repo LICENSE) | open | user fetches | confirmed-from-official-p | https://github.com/opensim-org/opensim-models |
| 127 | Virtual Population (IT'IS Foundation) overview | V2.0 / V3.x / V4.x | whole body | not stated; contact (contact address on the page) | paid / application | NONCOMMERCIAL | confirmed-from-official-p | http://itis.swiss/virtual-population/virtual-population/overview |
| 128 | XCAT phantom (Duke) | unknown | whole body | unknown | unknown | user fetches | unconfirmed | https://www.cs.virginia.edu/~xcat |
| 129 | CTSpine1K | unknown | spine CT | unknown | unknown | user fetches | unconfirmed | (address no longer answers, 2026-12-29) |
| 130 | VISCERAL Anatomy3 | unknown | whole body CT/MR | unknown | unknown | user fetches | unconfirmed | https://www.visceral.eu/benchmarks/anatomy3-open/ |
| 131 | Visible Korean / Chinese Visible Human | unknown | whole body | unknown | application | user fetches | unconfirmed | https://www.nlm.nih.gov/research/visible/visible_human.html |
| 132 | Julich-Brain atlas (EBRAINS) | unknown | brain | unknown | account (EBRAINS) | user fetches | unconfirmed | https://search.kg.ebrains.eu/ |
| 133 | UNC infant 0-1-2 atlases | unknown | brain infant | unknown | unknown | user fetches | unconfirmed | (address no longer answers, 2026-12-29) |
| 134 | IIT Human Brain Atlas | unknown | brain DTI | unknown | unknown | user fetches | unconfirmed | https://www.nitrc.org/projects/iit/ |
| 135 | AnyBody Managed Model Repository (AMMR) | unknown | musculoskeletal | unknown | unknown | user fetches | unconfirmed | (address no longer answers, 2026-12-29) |
| 136 | Duke-CSpineSeg | unknown | spine MRI | unknown | agreement/account | user fetches | checked by earlier job | https://data.midrc.org/discovery/H6K0-A61V/ |
| 137 | Spinal cord fMRI segmentation DB (OpenNeuro ds005143) | unknown | spine MRI | CC0 | open | ship | checked by earlier job | https://openneuro.org/datasets/ds005143 |
| 138 | MS-Multi-Spine, GM Seg Challenge | unknown | spine MRI | unknown | agreement/account | user fetches | checked by earlier job | https://portal.fli-iam.irisa.fr/ms-multi-spine/ ; (address no longer answers, 2026-12-29) |
| 139 | NAKO and SHIP population cohorts | unknown | spine MRI | controlled access | agreement/account | user fetches | checked by earlier job | https://transfer.nako.de ; https://transfer.ship-med.uni-greifswald.de |
| 140 | MR-RATE (Hugging Face Forithmus) | unknown | spine MRI | unknown | agreement/account | user fetches | checked by earlier job | https://huggingface.co/datasets/Forithmus/MR-RATE |
| 141 | TCIA collections (all 157 names read) | unknown | spine MRI | CC BY or TCIA restricted per collection | open | user fetches | checked by earlier job | https://www.cancerimagingarchive.net |
| 142 | Zenodo and Figshare cervical/neck searches | unknown | neck | n/a | open | user fetches | checked by earlier job | https://zenodo.org/api |
| 143 | OpenNeuro ds008783 masticatory muscle qMRI | unknown | muscle MRI | CC0 | open | ship | checked by earlier job | https://openneuro.org/datasets/ds008783 |
| 144 | UK Biobank body MRI | unknown | muscle MRI | by application | agreement/account | user fetches | checked by earlier job | https://www.ukbiobank.ac.uk |
| 145 | Osteoarthritis Initiative (OAI) | unknown | muscle MRI | registration plus agreement | agreement/account | user fetches | checked by earlier job | https://nda.nih.gov/oai |
| 146 | Lumbosacral canal and dural sac diameters in 604 adults | unknown | normal values | CC BY-NC-SA 4.0 | open | NONCOMMERCIAL | checked by earlier job | https://pmc.ncbi.nlm.nih.gov/articles/PMC5590400/ |
| 147 | Pediatric lumbar vertebra and dural sac sizes by MRI (6-17 y) | unknown | normal values | unknown | open | user fetches | checked by earlier job | (address no longer answers, 2026-12-29) |
| 148 | Pediatric cervical cord area by age | unknown | normal values | unknown | open | user fetches | checked by earlier job | https://escholarship.org/uc/item/810245x3 |
| 149 | QIMS: lumbar muscle fat fraction and volume prediction in healthy people | unknown | normal values | CC BY-NC-ND 4.0 | open | NONCOMMERCIAL | checked by earlier job | https://qims.amegroups.org/article/view/126986/html |
| 150 | Kronlage 2019: arm and leg nerve cross-section and T2 on MR neurography | unknown | normal values | closed | open | user fetches | checked by earlier job | https://doi.org/10.1007/s00062-017-0633-5 |
| 151 | Lower limb nerve reference values (ultrasound, not MRI) | unknown | normal values | CC BY-ND 4.0 | open | user fetches | checked by earlier job | https://pmc.ncbi.nlm.nih.gov/articles/PMC5895347/ |
| 152 | PILLAR paraspinal segmentation guide | unknown | muscle and nerve atlas | CC BY 4.0 | open | ship | checked by earlier job | https://pmc.ncbi.nlm.nih.gov/articles/PMC10666451/ |
| 153 | MR neurography atlas of brachial plexus and arm (177 structures, 2025) | unknown | muscle and nerve atlas | paper closed; atlas licence unknown | open | user fetches | checked by earlier job | https://doi.org/10.1016/j.clinimag.2024.110400 |
| 154 | AJNR review: 3T MR neurography of the brachial plexus | unknown | muscle and nerve atlas | no open licence recorded | open | user fetches | checked by earlier job | https://www.ajnr.org/content/34/3/486 |
| 155 | Open Anatomy Project (SPL atlases: head and neck, knee, abdomen) | unknown | anatomy atlas | 3D Slicer licence (knee); others not stated on the page | open | user fetches | checked by earlier job | https://openanatomy.org/atlas-pages |
| 156 | BodyParts3D / Anatomography | unknown | anatomy atlas | CC BY 4.0 | open | ship | checked by earlier job | https://dbarchive.biosciencedbc.jp/en/bodyparts3d/lic.html |
| 158 | IMAIOS e-Anatomy | unknown | anatomy atlas | commercial, all rights reserved; partly free | agreement/account | user fetches | checked by earlier job | https://www.imaios.com/en/e-anatomy |
| 159 | Headneckbrainspine MRI anatomy | unknown | anatomy atlas | unknown | open | user fetches | checked by earlier job | https://headneckbrainspine.com |
| 160 | WebPath radiologic anatomy index (Tel Aviv copy) | unknown | anatomy atlas | WebPath terms: see site | open | user fetches | checked by earlier job | https://webpath.med.utah.edu/webpath.html |
| 161 | University of Washington muscle atlas | unknown | anatomy atlas | copyright University of Washington, no reproduction | open | user fetches | checked by earlier job | https://rad.washington.edu/muscle-atlas/ |
| 162 | Gray's Anatomy 1918 (public domain) | unknown | anatomy atlas | public domain (US, 1918 edition) | open | ship | checked by earlier job | https://www.bartleby.com/107/ |
| 163 | Wikimedia Commons spine MRI category | unknown | anatomy atlas | per file (CC BY, CC BY-SA, CC0, public domain) | open | ship | checked by earlier job | https://commons.wikimedia.org/wiki/Commons:Licensing |
| 164 | MyoSegmenTUM thigh water-fat database | unknown | muscle and nerve atlas | paper CC BY 4.0; data licence not confirmed | agreement/account | ship | checked by earlier job | https://osf.io/svwa7 |
