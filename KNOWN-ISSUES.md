# Known issues

ACE is an early version. This list is kept as we work: a bug gets a number when it is found, and keeps it when it is fixed.
Nothing here is medical advice. Never put a person's scans, reports or name in an issue.

## Open

| No. | Where | What happens | Since |
|---|---|---|---|
| 1 | Bones | Where a traced bone is weak at one end, the reference bone is shown in place of the whole traced one | Dec 28, 2026 |
| 2 | Muscles | Traced neck muscles end in flat blocks at the edge of the scan | Dec 28, 2026 |
| 3 | Muscles | The reference belly wall starts in front of the ribs | Dec 28, 2026 |
| 4 | Small bones | Finger tips, teeth and nasal bones are simplified too far and look broken | Dec 28, 2026 |
| 5 | Nerves | Two spinal cords can show at once, the traced one and the reference | Dec 28, 2026 |
| 6 | Nerves | A large see-through slab stands in front of the thighs under Brain | Dec 28, 2026 |
| 7 | Tracing | Some traced pieces do not follow the scan. A shift between scans is being checked | Dec 28, 2026 |
| 8 | Fluids | Joint and spinal fluid shapes are not reliable. The layer is switched off for now | Dec 28, 2026 |
| 9 | Between scans | The body between two scans is an average one, marked as reference | Dec 28, 2026 |
| 10 | Coverage | Few normal numbers so far. The height range shown is too narrow, and the body of example person B is incomplete | Dec 28, 2026 |
| 11 | X-ray | No tool for X-rays yet | Dec 28, 2026 |
| 12 | Anatomical body reference | Built on your computer from BodyParts3D only: skin, the three intercostal muscle sheets and the left bronchopulmonary segments are missing, and the Human Reference Atlas parts of the older build (cord segments and others) are not rebuilt | Dec 29, 2026 |
| 13 | Anatomical body reference | The built body is not made lighter and has no baked shading: it is heavy on a phone and flatter than the older build | Dec 29, 2026 |
| 14 | Materials | The Spine Generic scans come from the project's public file store over HTTPS (the official way is git-annex); the Spine Generic many-person set and the tracing tools are links only | Dec 29, 2026 |
| 15 | Pipeline | The female reference has female pelvic organs and breasts only; its other parts are male shapes. Not yet tried in a full run | Dec 29, 2026 |
| 17 | Pipeline | The one start (`ace start`, scans in, traced, points database, level 1, merge, body) ran from empty on the two example people (examples only) before this package was made. The package copy of it has had the tests and import checks only, no full tracing run | Dec 29, 2026, changed Dec 30, 2026 |
| 18 | Joints | Joints are looser than in the first merge: distance to the person's own points, middle of 95 of 100 distances, was 6.0 mm (example person A) and 5.8 mm (example person B); the worst tenth 9.5 mm. Bone joints off by more than 3 mm: 7 of 384 (A), 3 of 384 (B) | Dec 30, 2026 |
| 19 | Back muscles | Back muscles are less exact than the front: a muscle end can hang loose, and gaps show at the knees below the traced area | Dec 30, 2026 |
| 20 | Heart | The heart sits 11 to 12 mm from its traced points | Dec 30, 2026 |
| 21 | Right lung | The right lung does not follow its traced points as well as the left | Dec 30, 2026 |
| 22 | Calf | A loose strip (a tendon) stands at the calf of example person B | Dec 30, 2026 |
| 23 | Muscles | Soft parts that cross or overlap each other at their edges are listed in the check table, not pushed apart (the push-out step is switched off) | Dec 30, 2026 |
| 24 | Tracing speed | Tracing the spine is slow: it is the longest tracing step, and without a graphics card it is much slower still | Dec 30, 2026 |
| 25 | Merge | Other known distances: the spinal cord 27 mm (example person A) and 19 mm (example person B) from its points; the vertebrae outline as a whole up to 17.5 mm (single vertebrae 4 to 11 mm); upper arm bones 8 to 11 mm; one lower rib end on example person B is free; the outer nose stands out too far; 40 (man) and 44 (woman) traced parts are over their 1 mm scan limit | Dec 30, 2026 |
| 26 | Reference tables | `ace reference` makes `contacts`, `mirror` and `parts` exactly as the tables the merge was first run with (checked on both sexes: 28,214 and 28,041 touching pairs, 1,179 mirror pairs each, every row of `parts`). `encl` (which part lies inside which) is not the same every time it is made: the inside test uses rays, and where a part lies on the surface of another (spinal cord tracts in the dura, small vessels in a lobe, muscle in a fascia) the ray tracer (embree) decides differently from run to run. About 4 of 100 enclosed parts differ between two runs of the same code on the same input (14 to 19 of 487 in three runs, also against the tables used first). Shares move and a pair can drop out or come in; the merge uses pairs with a share of 0.5 or more. The full lists of differences are not kept in this repository | Dec 30, 2026 |
| 27 | Mac | `ace reference` crashed (segmentation fault) inside Embree on an Apple silicon Mac with Python 3.14 (embreex 4.4.0). With Python 3.12.16 it works: `ace reference --sex M` in 48 s (Dec 31, 2026), same enclosed parts, mirror partners and parts table as on Windows, 28,371 contacts against 28,373. So Embree is installed on a Mac below Python 3.14 only; with 3.14 the slower ray test took 51 minutes on an Apple M3 Max | Dec 31, 2026 |
| 28 | Mac, processor only | No full tracing run has been made on a Mac or on a computer without an NVIDIA card: install, tests, the reference build and `ace start --dry` only | Dec 31, 2026 |
| 29 | Closest body | `ace start --closest` is off: 29 of 1,248 listed bodies can be matched against, mostly old people (CT); no young adult man within the database's own limit; on two women the closest body did not beat the plain reference at level 1 | Dec 31, 2026 |

## Fixed, not yet confirmed on a phone

| No. | Where | What happened | Fix |
|---|---|---|---|
| 12 | Categories | Parts without a category were filed under organs, so the skeleton looked broken | Every part takes its category from the reference by ID, and a page with one missing is not built |
| 13 | Fat | Belonged to no button | Goes on and off with Muscles |
| 14 | Tapping | Tapping fat hid everything else | A tap no longer changes which layers are on |
| 15 | Slider | Stopped responding while a cut was open | The cut is redrawn when the slider stops |
| 16 | Scan images | Loose slice lines floated in the air with no cut open | Lines show only with a cut |
| 17 | Pipeline | The one start (`ace start`, scans in, traced, points database, level 1, merge, body) ran from empty on the two example people (examples only) before this package was made. The package copy of it has had the tests and import checks only, no full tracing run | Dec 29, 2026, changed Dec 30, 2026 |

## Limbs

The pipeline places arms and legs from the bones that were traced and the anatomical body reference only. Limbs that were not traced may therefore sit less exactly than the rest of the body. Check them by eye before you rely on them.

## Reporting a bug

Add `?log` to the page's address to open the debug log. It is kept on your device only. Copy the last lines, and say what you tapped just before.
