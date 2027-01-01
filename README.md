# ACE: Anatomical Comparison Environment

ACE puts a medical image where it belongs inside a 3D body. This is a proof of concept: it may have errors. It is for education and research only, gives no medical advice and is not a medical device.

**Source available, not "open source".** Free for private persons, universities, nonprofits and small businesses, for personal use, noncommercial research and noncommercial education. Everyone else, commercial use and clinical use need Jamie Moshe Straz's written permission first. Read the [LICENSE](LICENSE). Changes and fixes are welcome (section 7 of the license).

**Patent pending.** ACE, Anatomical Comparison Environment, by Jamie Moshe Straz, AIA, [Studio 3](https://studio3.space).

**See your own medical imaging in place, inside a 3D body, beside an anatomical body reference.**

Most people find it hard to read what is essentially a section view of the body. ACE puts each picture where it belongs in a 3D model, so you can see where it is and what is around it.

> For education only. ACE does not replace a trained professional, gives no diagnosis, and is not a medical device.
> This is a proof of concept. How you lie, sit or stand changes the picture, and so do many other things. A difference may mean nothing.

<table><tr>
<td align="center" width="33%"><img src="docs/ace-image-in-place.jpg" width="100%" alt="An MRI image standing at its place in the 3D body, with the traced spine in red"><br><sub>ACE, patent pending. © 2026 Jamie Moshe Straz, AIA, Studio 3</sub></td>
<td align="center" width="33%"><img src="docs/ace-layers.jpg" width="100%" alt="The body with muscles, vessels and bones shown together"><br><sub>ACE, patent pending. © 2026 Jamie Moshe Straz, AIA, Studio 3</sub></td>
<td align="center" width="33%"><img src="docs/ace-part-tapped.jpg" width="100%" alt="One vertebra tapped: its name, its source image with the outline, and what it is"><br><sub>ACE, patent pending. © 2026 Jamie Moshe Straz, AIA, Studio 3</sub></td>
</tr></table>

Left to right: an MRI image at its place in the body, the layers together, one tapped vertebra with the image it was traced from. Screenshots of the page that the pipeline builds.

*The person shown is a volunteer of a public dataset: Hinge et al., Scientific Data 13, 1817 (2026), [doi 10.1038/s41597-026-08157-4](https://doi.org/10.1038/s41597-026-08157-4), [CC BY 4.0](https://creativecommons.org/licenses/by/4.0/). Body: [Z-Anatomy](https://github.com/Z-Anatomy/Models-of-human-anatomy), CC BY-SA 4.0, built on BodyParts3D, © The Database Center for Life Science, CC BY 4.0. Both were changed: traced, fitted together and colored. These three pictures are shared under [CC BY-SA 4.0](https://creativecommons.org/licenses/by-sa/4.0/).*

## Quick start (Windows and Mac)

1. Install Python 3.9 or newer from [python.org](https://www.python.org/downloads/) (Windows: tick "Add Python to PATH").
2. On this page press **Code**, then **Download ZIP**, unzip it, and open the folder `app`.
3. **Windows:** double-click `look.bat`. **Mac:** double-click `look.command` (the first time: right-click it, then Open).
4. A page opens in your browser. Press **Get the materials**: it shows each item's name, size and license, then downloads from the official place.
5. To bring in your own scans: double-click `ace.bat` (Windows) or `ace.command` (Mac), choose your files, then open `look` again.

Your scans never leave your computer. The longer pipeline that traces scans (`ace start`) is described further down; it needs more installed and is slower.

## This repository is code only

No scan file and no body model is stored here, and none is in its history. The three screenshots above are the only thing here made from them. The public sets ACE uses are **materials**: a list of links to their official places, with license, credit, size and checksum, in [MATERIALS.md](MATERIALS.md) (for people) and [materials.json](materials.json) (for the program). You download them yourself, to your own computer. Where a source asks for an account or an agreement, ACE shows the link and what to do there, and does nothing for you.

## Start

There are two ways in. The quick one below shows the reference body and your pictures. [The pipeline](#the-one-start-from-the-scans-to-the-merged-body) further down traces your scans.

For the quick way you need Python 3.9 or newer ([python.org](https://www.python.org/downloads/)).

1. Press **Code**, then **Download ZIP**, and open the folder `app`.
2. Mac: double-click `look.command` (the first time: right-click it, then Open). Windows: double-click `look.bat`.
3. A page opens in your browser. It says what to get and has one button, **Get the materials**. It shows each item's name, size and license first, then downloads from the official place, checks the checksum, and goes on after a break. The anatomical body reference is then built on your computer from what was downloaded.
4. To bring in your own scans, double-click `ace.command` (Mac) or `ace.bat` (Windows), choose your files (DICOM files, a folder, a ZIP, a disc, or screenshots), then open `look` again.

The same from a terminal:

```
python3 -m venv .venv              # Windows: python -m venv .venv
source .venv/bin/activate          # Windows (Git Bash): source .venv/Scripts/activate
python3 -m pip install -e .
ace materials list                 # what there is, its size and license
ace materials get bodyparts3d      # shows name, size and license, asks, then downloads and builds the anatomical body reference (--yes: no question)
ace materials get default          # the set that the page's button gets
```

## The one start: from the scans to the merged body

One command takes MRI scans in, traces them, keeps the points in one database, fits the reference body to them (level 1), merges the parts and builds the body. The code is in `src/ace/pipeline/`. It writes body files, and the page to look at them when `ACE_PAGE_CODE` is set to the folder `src/ace/page/code`.

**Read this first.** This version has had tests, install and dry runs only on a clean clone, not a full tracing run: see [KNOWN-ISSUES.md](KNOWN-ISSUES.md).

### What you need

- [git](https://git-scm.com) and [Blender](https://www.blender.org/download/) (free). If ACE does not find Blender, set `ACE_BLENDER` to the program.
- Python 3.10 or newer for ACE, **and Python 3.11** for MuscleMap: it pins older packages that do not install on newer Python.
- About 20 GB of free disk.
- For reasonable speed, an NVIDIA card (the spine tool states a need of 12 GB of free card memory). See [Without an NVIDIA card](#without-an-nvidia-card).

On Windows use Git Bash, write `python` where the lines below say `python3`, and write `Scripts/activate` and `Scripts/python` where they say `bin/activate` and `bin/python`.

### Install (once)

```
git clone https://github.com/STUDIO3space/ACE.git
cd ACE
python3 install.py --sex F        # Windows: python install.py --sex F      (--sex M, or MF for both)
```

`install.py` makes everything **inside the ACE folder**: its own environment `.venv` (ACE, TotalSegmentator, TotalSpineSeg; on Windows with an NVIDIA card the CUDA build of torch first), its own MuscleMap environment (Python 3.11) in `materials/tools/`, the public materials the reference body is built from (it shows name, size, license and checksum first), the reference body and its tables. It writes `state/tools.json` so that `ace start` finds the tools. It needs git, Blender and, for MuscleMap, a Python 3.11 (`py -3.11`, `python3.11` or [uv](https://docs.astral.sh/uv/)). A stop is not a loss: run the same line again. `--local FOLDER` lets a copy you already hold of the same public file stand in for a download, used only when its sha256 is the one in `materials.json` (this is also the way for a source that refuses scripts, such as the University of Denver page). `state/INSTALL-TIMES.tsv` has the seconds of each step.

What the lines do, one by one, if you prefer them by hand:

```
python3 -m venv .venv
source .venv/bin/activate
# Windows with an NVIDIA card only, before the next lines:
#   python -m pip install torch torchvision --index-url https://download.pytorch.org/whl/cu126
python3 -m pip install -e ".[pipeline,merge]"
python3 -m pip install TotalSegmentator totalspineseg
```

The merge uses `pyceres` ([Ceres solver bindings](https://pypi.org/project/pyceres/), the `merge` extra); without it the merge stops and says so. TotalSegmentator and TotalSpineSeg download their weights by themselves the first time they are used.

### Stand-alone run: the guard

`ace start --guard ...` runs with an audit hook (`src/ace/guard.py`) in every Python process of the run, the tracing tools too. It refuses to read anything outside the ACE folder, the system (Windows, Program Files, the folders of the running Python, the installed fonts of the user) and the scan folders you name, and to write anything outside the ACE folder. A refused file is printed (`GUARD REFUSED read PATH`), written to `GUARD-REFUSED.log`, and stops that step: it means something the copy needs is missing from the package, so please report it (`report-bug.js`). The profile, temp, cache and tool-weight folders of the run are put inside the ACE folder (`state/`). The work folder must lie inside the ACE folder. The guard watches file names; a program that is not Python is checked only at the moment it is started. It is not a sandbox against hostile code.

### Build the reference body (once)

```
ace materials get z-anatomy --yes
ace materials get hra-female --yes      # only if you will trace a woman
ace materials build reference           # Blender reads the file; several minutes
ace reference --sex M                   # the tables the merge needs; --sex F, or MF for both
```

`ace reference` checks which parts lie inside which by shooting rays. On Windows, Linux and a Mac with Python below 3.14 it uses Embree (48 s for one sex on an Apple silicon Mac). On a Mac with Python 3.14 it uses a slower way and takes much longer: 51 minutes for one sex (`--sex M`) on an Apple M3 Max, one processor core, with no progress lines during the last 48 minutes.

The reference body is built from Z-Anatomy on your computer and stays under [Z-Anatomy's license](https://github.com/Z-Anatomy/Models-of-human-anatomy/blob/master/License.txt) (CC BY-SA 4.0 before 2027), built on BodyParts3D. For a woman, the female reference is the same body without the male-only parts, plus the female pelvic organs and breasts of the [Human Reference Atlas](https://humanatlas.io/3d-reference-library) (CC BY 4.0; made from the Visible Human female). Its muscles and bones are male shapes, placed on her traced bones.

### The model slot

`ace start --model FOLDER` takes the reference body of the run from a folder with `model.glb` (or the one `*.glb` there) and `CATALOG.tsv`: every catalog row (column `aim`) is matched to its mesh by aim, no row without a mesh and no mesh without a row, or the slot refuses and nothing starts. For a test without a published model, `python -m ace.pipeline.model_slot stand-in materials/reference/std_parts-F.pkl FOLDER` writes a stand-in from the reference body (for tests only; it is not a woman).

### Try it on the example people

The man and the woman below are **examples only**: they show that the steps run. ACE is for anyone: each person starts from the reference body of their sex, and choosing the closest body of a database is built but off (see "The closest body" below).

Two healthy volunteers, 28 years old (Hinge et al., Scientific Data 13, 1817 (2026), [doi 10.1038/s41597-026-08157-4](https://doi.org/10.1038/s41597-026-08157-4), CC BY 4.0; [the dataset](https://huggingface.co/datasets/DEPICT-RH/Multimodal-HC)). Never try to find out who they are. The man is `sub-000`, the woman `sub-037`. Both download into one folder, and ACE takes every scan in a folder as one person, so copy each person into their own:

```
ace materials get healthy-example-people --yes
mkdir -p work/man/scans
cp ~/ACE/materials/healthy-example-people/sub-000_* work/man/scans/
ace start --work work/run1 --dry man=work/man/scans:M     # checks everything, traces nothing
ace start --work work/run1 man=work/man/scans:M
```

For the woman use `sub-037`, `work/woman/scans` and `:F`.

### The closest body (off by default)

`ace start --closest` makes every person start from the closest body of the database instead of one reference per sex: it scores each body on sex, age, height and weight (each only if you give it: `--age 34 --height 168 --weight 62`, or `--age NAME=34`) and on the rough sizes read from the overview scan (trunk, shoulders, hips, chest width and depth, thigh bone and upper arm bone), takes the closest, and writes `body/NAME/closest/MATCH.tsv` (ranks, distance per measure, why, what is unknown). Part names, numbers and links always stay those of the reference atlas. If nobody is close enough, or too little was measured, it says so and the plain reference is used.

The two example people are examples only. They are in the database like any other body, and a person is never matched to themselves.

Today the database lists 1,248 bodies; **29 can really be matched against** (healthy, sex known, at least 4 of the 8 rough sizes whole and not cut by a scan edge). Most of the 1,248 are CT scans of one part of the body or of people with a disease. **It is off by default: the first proof (3 people) did not show it better than the plain reference**, so ACE makes no claim that it is.

### Your own scans

The one start reads NIfTI files (`.nii.gz`), MRI only; CT and X-ray are left out. From DICOM, make them with [dcm2niix](https://github.com/rordenlab/dcm2niix) (`dcm2niix -z y -o OUTFOLDER DICOMFOLDER`); keep the `.json` files it writes beside the scans. Then:

```
ace start --work work/run1 --dry me=path/to/scans:F
ace start --work work/run1 me=path/to/scans:F
```

`NAME=SCANFOLDER:M` or `:F`; several people can be given. If a run stops, run the same line again with `--resume`. Results are in the work folder: `points.db`, `body/NAME/` (level 1), `uni-NAME` (the merged body), `TIMES.tsv`, `START.log`, `PROGRESS.md`, `status.tsv`. If level 1 fails its own limits for a person, that person stops there and `status.tsv` says why. **The work folder holds your private images and tables: never share or commit it.**

Other places can be set with `ACE_MATERIALS` (default `~/ACE/materials`), `ACE_REFS` (`<ACE_MATERIALS>/reference`), `ACE_PY_TS`, `ACE_PY_TSS`, `ACE_PY_MM` (the Python of each tracing tool; default: the Python that runs ACE) and `ACE_MUSCLEMAP_SRC`.

### Without an NVIDIA card

Tried on a Mac with Apple silicon: install, tests, building the reference body and `ace start --dry`. **Not tried: a full tracing run on a Mac or on a processor-only computer.** ACE measures the computer and asks the tools for the Apple graphics (`mps`) or the processor instead of the NVIDIA card; whether every tool gets through that way is not known. Expect it to be very slow. The quick way (`look`, above) needs no graphics card.

## What it does

| Step | What happens |
|---|---|
| Bring in | Reads DICOM, sorts it by series, checks order, spacing, left and right. Says what is missing. |
| Place | Finds landmarks with a published tool and puts the pictures at their place in the anatomical body reference. Says the error in millimeters, or says that it could not place them. |
| Outline | Published tools trace bones, discs, muscles and organs. You choose which ones to install. |
| Compare | Measures the outlines against public data for your age and sex. Smaller than the measuring error means "same". |
| Look | Turn the body, cut it along three directions, slide through the pictures, switch systems on and off, light or dark. |

Placing needs `pip install TotalSegmentator`. Outlining and comparing are the Python package in `src/`:

```
ace materials get spine-generic-single
ace run ~/ACE/materials/spine-generic-single/sub-douglas_T2w.nii.gz --sex M --age 38 --height-cm 175 \
        --source valosek-pam50-norms --source spine-generic-single
```

## Not in this version

- In the app (`look`), whole-body fitting of the reference: pictures are placed as one rigid piece. The pipeline above fits the reference to traced bones.
- A female reference body with female muscles and bones (today only the organs are female).
- Reading a radiology report and showing its findings on the body.
- Accuracy tested against doctors' outlines on enough people. Please do not judge a scan by it.
- The anatomical body reference built on your computer has the BodyParts3D parts only. The Human Reference Atlas parts and baked shading of the older build are not rebuilt yet.

## Your data stays with you

Everything runs on your own computer. No account, no server, no tracking, no upload. ACE downloads only the materials you choose.
Before you show or share a scan, read [docs/BEFORE-YOU-SHARE.md](docs/BEFORE-YOU-SHARE.md): a name can hide in the file, in the picture, and in a face.

## Credits

The anatomical body reference is built from BodyParts3D, © The Database Center for Life Science licensed under CC Attribution 4.0 International. Every material, tool and library is listed with its license and credit in [MATERIALS.md](MATERIALS.md) and [THIRD-PARTY.md](THIRD-PARTY.md). To add a tool or a database, see [CONTRIBUTING.md](CONTRIBUTING.md).

© 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3.

## License

[ACE LICENSE, version 2](LICENSE): source available. Free for private persons, universities, nonprofits and small businesses, for personal use, noncommercial research and noncommercial education, with credit. Everyone else, commercial use and clinical use need written permission. Patent pending. The materials ACE fetches keep their own licenses ([MATERIALS.md](MATERIALS.md), [THIRD-PARTY.md](THIRD-PARTY.md)).
