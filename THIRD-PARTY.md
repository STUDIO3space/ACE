# What ACE uses, and its licenses

The one list is [MATERIALS.md](MATERIALS.md) (for people) and [materials.json](materials.json) (for the program): every public set, body model, tracing tool and bundled library, with its official page, license, credit, size and checksum, read at the source on 2026-12-29.

Nothing from those sets is stored in this repository. Three notes that the table cannot hold:

- **Not shipped, on purpose:** Z-Anatomy (the pipeline reference is built from your own download). Its license is share-alike, with an inner ear and a kidney that are non-commercial already, and it turns non-commercial for anything shared from 2027. It is in the list for people who want it, never built into the anatomical body reference.
- **Non-commercial tools (off by default, you install them yourself):** nnInteractive weights, NV-Segment-CTMR weights, SpineNet V2. TotalSegmentator tasks that need a license (tissue types, face, brain structures, thigh and shoulder muscles, arm and leg bones, heart chambers) are not used.
- **Icons:** OPEN. Before release, one line per icon with its creator (CC BY 3.0, Noun Project).

## The reference body

Z-Anatomy (CC BY-SA 4.0 before 2027) is never shipped: you download it and Blender (GPL, a separate program you install) reads it on your computer.

## The merge's joint solver (pyceres and Ceres), checked 2026-12-30

The merge solves the bone joints with Ceres (`src/ace/pipeline/merge/connect_ceres.py`); the rules table says `bone_solver ceres`. Both are separate programs you install (`pip install pyceres`); nothing of them is in this repository.

| Program | License | Read at | Credit |
|---|---|---|---|
| pyceres (Python bindings, cvg/pyceres) | Apache-2.0: the LICENSE file in its repository, the GitHub license record and the PyPI page (version 2.6) all say so | github.com/cvg/pyceres, pypi.org/project/pyceres | pyceres authors, Computer Vision and Geometry Lab, ETH Zurich |
| Ceres Solver | BSD-3-Clause ("Copyright 2023 Google Inc. All rights reserved."): the LICENSE file of ceres-solver/ceres-solver | github.com/ceres-solver/ceres-solver | Ceres Solver authors, Google Inc. |

Both allow use and redistribution, also commercial, with their notices kept. Ceres stays (the test on the saved spines and shoulders found it holds better than the linear solver; KNOWN-ISSUES). Open: the Windows wheel of pyceres carries compiled libraries of others (SuiteSparse parts, OpenBLAS, LAPACK, glog, gflags, the MinGW runtime) with licenses of their own, among them parts of SuiteSparse that are GPL; the wheel's own license folder lists them. This package does not ship the wheel and does not link it. Before anyone hands a wheel on (not just installs it), read those files.


## Python packages `pip install` brings in

None of these is stored in this repository. Versions and license names as their own package metadata states them, read on 2026-12-31 (macOS install of `.[pipeline,merge,test]`; versions will differ over time).

| Package | Version read | License |
|---|---|---|
| contourpy | 1.4.0 | BSD-3-Clause |
| cycler | 0.12.1 | BSD (see its LICENSE file) |
| DracoPy | 2.2.0 | Apache-2.0 |
| et_xmlfile | 2.0.0 | MIT License |
| fast_simplification | 0.2.0 | MIT |
| fonttools | 4.69.1 | MIT |
| ImageIO | 2.39.0 | BSD-2-Clause |
| iniconfig | 2.3.1 | MIT |
| kiwisolver | 1.5.1 | BSD (see its LICENSE file) |
| lazy-loader | 0.6 | BSD-3-Clause |
| matplotlib | 3.11.2 | Python Software Foundation License |
| networkx | 3.7 | BSD-3-Clause |
| nibabel | 5.5.0 | MIT |
| numpy | 2.6.0 | BSD-3-Clause AND 0BSD AND MIT AND CC0-1.0 |
| openpyxl | 3.1.5 | MIT License |
| packaging | 26.4 | Apache-2.0 OR BSD-2-Clause |
| pillow | 13.0.0 | MIT-CMU |
| pluggy | 1.7.0 | MIT License |
| psutil | 7.2.2 | BSD-3-Clause |
| pyceres | 2.6 | Apache Software License |
| pydicom | 3.0.2 | MIT License |
| Pygments | 2.21.1 | BSD-2-Clause |
| pyparsing | 3.3.4 | MIT |
| pytest | 9.2.0 | MIT |
| python-dateutil | 4.0.0 | BSD-3-Clause |
| rtree | 1.4.1 | MIT |
| scikit-image | 0.26.0 | BSD (see its LICENSE file) |
| scipy | 1.18.1 | BSD (see its LICENSE file) |
| setuptools | 84.2.1 | MIT |
| shapely | 2.2.0 | BSD-3-Clause |
| simpleitk | 2.6.0 | Apache-2.0 |
| tifffile | 2026.12.12 | BSD-3-Clause |
| trimesh | 5.2.6 | MIT License |
| typing_extensions | 4.16.0 | PSF-2.0 |
| tzdata | 2026.6 | Apache-2.0 |
| embreex (not on a Mac with Python 3.14; wraps Intel Embree, Apache-2.0) | 4.4.0.post1 | BSD-2-Clause |
| pypdf (`pdf` extra) | not installed here | BSD-3-Clause |
| colorama (Windows only), exceptiongroup and tomli (Python below 3.11) | not installed here | BSD-3-Clause, MIT, MIT |

The three tracing tools and what they pull in (PyTorch, nnU-Net, MONAI and more) are installed by you into your own environments: TotalSegmentator (Apache-2.0), TotalSpineSeg (LGPL-3.0), MuscleMap (MIT). Their own dependencies are not listed here.
