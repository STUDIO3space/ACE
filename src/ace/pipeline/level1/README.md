# level1: move, turn, size per part (no bending)

Call:  `python -m ace.pipeline.level1.l1 POINTS.db PERSON REF.pkl OUTDIR`
(REF.pkl is the standard-parts pickle of the person's sex, e.g. std_parts-F.pkl or std_parts-M.pkl.)

Out:   `OUTDIR/moves.pkl` (per unit s, R, t; reference part ids), `OUTDIR/check.txt` (PASS or FAIL).
Steps: `run` (markers, align, stick figure, checks) -> `gate` (repeat test of markers) -> `stretch` (per-part fit) -> moves + check.
Then, run by the driver: `python -m ace.pipeline.level1.hang MOVES.pkl REF.pkl OUT.pkl`.

Not placed: reference parts that are neither skeleton nor have points. Skeleton without points takes its neighbour's move
(and `hang` then hangs parts without points from the joint of their scanned neighbour).
