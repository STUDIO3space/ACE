# Study folder and mesh format (the contract between ACE's engine, its data and any screen)

A study is a folder of plain files. A screen (the one-file page, an app) only needs to read these:

| File | Content |
|---|---|
| `study.json` | anonymous id, shape, voxel size in mm, orientation, whether the scale is real |
| `profile.json` | sex, age, height typed by the user (optional) |
| `masks/<plugin>.nii.gz` + `.json` | label images and names, with the plug-in card (version, licences) |
| `meshes.json` | `{"unit":"mm","axes":"RAS","parts":[...]}` |
| `measures.json` | `{"measures":{name:{value,error,unit,note}}}` |
| `normal.json` | references used, with licence and the numbers (n, mean, sd) |
| `compare.json` | rows: yours, reference, difference, error, above_error, says |
| `intake.json` | records from other health files, names removed |
| `ace.html` | the one-file page |

Every part says where it came from: `source` = {study, series, scan_type, scan_date, voxel_range (per axis, first and last voxel), tool, tool_version, tool_licence, scale ("read from the file" or "fitted"), other_tools_agree, outline_per_slice (which mask and label)}. A part from a standard set (not from the person's scan) carries `source: {"standard_set": name, "licence": ...}` instead and is never shown with a scan image that is not its own.

Mesh part: `{"name","source","group":"bone|disc|nerve|muscle|other","tool","sure":"clear|less sure|guess","sure_why","voxels","watertight":true|false,"verts":[[x,y,z],...],"faces":[[a,b,c],...]}`
in millimetres, axes Right-Anterior-Superior. A mesh atlas for the reference side goes in `meshes_reference.json` in the same format.
Parts from other jobs (full body, age reference) are the same format: drop them in as `meshes.json` parts or `meshes_reference.json`.
