# Reference database source files

One JSON file per database in `~/.ace/sources/` (or `src/ace/sources/` in the repository). ACE never stores the data in the repository.

```
{ "id": "short-name", "title": "...", "kind": "table | repeatability | demographics | link",
  "license": "copied from the database page", "citation": "...", "landing": "address", "notes": ["..."],
  "files": [ { "url": "https://...", "save_as": "name.csv", "sha256": "optional pin", "member": "path inside a zip, optional",
      "table": { "format": "csv|tsv",
                 "people_columns": {"sex": "col", "age": "col", "height": "col"},
                 "measures": [ {"name": "cord_area_C2_C3", "column": "col", "where": {"col": "value"}, "unit": "mm2"} ] } } ] }
```

* `table`: one row per person; ACE keeps rows matching the user's sex, age (+-5 years) and height (+-8 cm) and reports n, mean, sd.
* `format: "meansd"`: a printed norm table (rows like "Disc C2-C3", cells like "74.84 ± 8.03"); `applies_to: {"sex": "M"}` picks the table for the user's sex, `n` is the number of people, `row` and `column` pick the cell; optional `cohort: {age_mean, age_sd, ages}` at the top level lets ACE warn when the user is far outside the ages in the database.
* `repeatability`: one person scanned many times; gives the scan-to-scan error, not a norm.
* `demographics`: counts how many people match; no measurements.
* `link`: just a pointer (for databases ACE cannot download yet).
* The first download is pinned by sha256; if the file changes later ACE refuses it. A wrong `sha256` removes the file.
* Measure names must match names ACE measures (see `ace.compare.measure`): `cord_area_C2_C3`, `cord_area_at_C3` ... `height_vertebra_C4`, `volume_spinal_cord`.
* Copy `src/ace/sources/published-table.example.json` to start.
