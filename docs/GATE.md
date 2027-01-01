# The old-faults gate

One script check for each row of a list of faults that came back more than once. Generic: it reads the reference's own tables (names, systems, families, which part encloses which, left/right partners, touching pairs) and names no part and no person.

    python tests/gate_checks.py --kind body|page --path FOLDER --refs REFS_DIR --tag M|F --ref-file std_parts-M.pkl [--other-ref-file std_parts-F.pkl] [--merged-tsv MERGED.tsv | --left-out LEFT.tsv] [--page-js app.bundle.js]
    python tests/gate_asks.py PAGE_FOLDER --refs REFS_DIR --tag M|F

`body` reads every glb of a merged body folder, `page` reads PAGE/person/*.glb. The body is first fitted onto the reference by the parts both hold (so frame and size do not matter).
A check that could test nothing says NOT CHECKED, which is not a pass. The numbers live in `src/ace/pipeline/merge/data/gate.tsv`.

The rule behind the covering-layer row is `cover inside` in rules.tsv: what the reference holds inside a layer stays inside it, skin and sheets included (`rulekit.cover_tested`, `l2.cover_scan`, tried on made-up bodies only until a full run).
