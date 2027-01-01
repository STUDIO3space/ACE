# Segmentation plug-ins

One interface (`ace.segment.Plugin`). A plug-in has: `name`, `version`, `license_code`, `license_weights`, `license_checked` (date you read them at the source), `finds`, `source`, `default`, `bundled`, and two methods:

* `available()` -> `(True, "")` or `(False, "how to install it")`
* `run(volume_path, workdir)` -> `(label_nifti_path, {int_label: "part_name"})`; the label image must be on the SAME grid as the input.

Part names are shared across plug-ins (`spinal_cord`, `vertebra_C3`, `disc_C4_C5`, ...). When two plug-ins find the same name, ACE compares them and lowers the "how sure" if they disagree.

Rules: `default = True` only if BOTH code and weights allow open use, read from the LICENSE at the source. A non-commercial tool is `default = False`, `bundled = False`; ACE runs it only with `--plugin NAME --i-accept-license`, and never installs it.

Your own plug-in: save a .py with a `Plugin` subclass in `~/.ace/plugins/`, or register an entry point in group `ace.plugins`.

Where ACE looks for the tools: PATH, or the variables `ACE_TOTALSPINESEG`, `ACE_TOTALSEGMENTATOR`, `ACE_MM_SEGMENT` (full path to the program). Install each tool in its own Python environment: their requirements often clash.
