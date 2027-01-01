# ACE intake: how to use (version @VERSION@)

For education only. Not medical advice.

Brings your scans into one folder that the ACE viewer opens. Everything stays on your own computer.

## Start
- Mac: double click `ace.command`. The first time, macOS may refuse: right click it, choose Open.
- Windows: double click `ace.bat`.
- You need Python 3.9 or newer (python.org). The starter adds the one library it needs, pydicom, the first time (needs the internet once).
- A page opens in your browser. It is served by your own computer only.

## Choose what you have
1. Original DICOM files are best: files, a folder, a ZIP, or a disc.
2. "I am signed in at my portal": you sign in yourself in your own browser and use the site's own download button. ACE never asks for, sees or stores a password, code or cookie. Then tap Check Downloads.
3. No download button: ask the clinic's radiology or records office for your original DICOM images. In the United States you have a right to a copy in the electronic form you ask for if they can readily make it (45 CFR 164.524).
4. Only screenshots: choose them. One picture is enough to start. Their scale is not known.

## Progress, stopping and going on
- Before anything starts ACE checks this computer (Python, pydicom, disk space, the standard body: it is not shipped, press "Get the materials" in look.py to get it) and says in one line what is missing.
- One line always shows the step, how many of how many, and what is stuck and how to fix it.
- You sign in at your portal once, yourself. If the site signs you out, sign in again: files already downloaded stay.
- Closed or interrupted: start ACE again and it goes on from the last saved file.
- Originals come first: before using screenshots ACE looks for original files on a disc or in Downloads. From screenshots alone, spacing and scale are estimated.
- The intake check in `report.txt` lists every series (registrations too), the order, left and right, and anything missing.

## If something is missing
A small window asks only for what the files do not say: date of birth, weight, height, gender. You can skip it; an adult average is then used and it says so. It is saved on your device only.

## What you get
A folder under `ACE/people` in your home folder:
- `person/`: the folder the viewer opens (put it beside the viewer's `index.html`).
- `originals/`: copies of your DICOM files, sorted by study and series.
- `report.txt` and `intake.json`: what was read, the intake check, which tags were missing, which files were damaged.

These hold your private scans. Do not share them by accident. Screenshots may show your name inside the picture.

## Without the window
    python ace.py PATH [PATH ...] --no-window --out FOLDER
    python ace.py --howto

## Updates
At each start ACE looks for a newer version, takes it only if its checksum fits and it passes its own check, keeps the last working one, and goes back by itself if not. It works offline. No update address is set yet.

© 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3.

## Placing the scans on the standard body (optional, needs TotalSegmentator)
After the scans are in, ACE looks for landmark parts (vertebrae, kidneys, hip bones and so on) with the published tool TotalSegmentator, matches them to the same parts of the standard body and moves each study, as one rigid piece, into its place. It says the error in millimetres. If a study cannot be placed (too few landmarks, only localizer pictures, the tool is not installed, the landmarks do not agree), it says why on screen and leaves the study unplaced; it is never drawn in a wrong place. Install once: `pip install TotalSegmentator`. Turn it off with `--no-place`. For education only. Not medical advice.
