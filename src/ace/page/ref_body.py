#!/usr/bin/env python3
# © 2026 Jamie Moshe Straz, AIA / Studio 3.
"""ref_body.py REFS M|F OUT.pkl : the UNTOUCHED reference body (std_parts-M/F.pkl, never fitted) as a body.pkl the page builder reads.
Every part with a mesh is carried as-is (status 'with the body' = not scanned). Parts without a mesh (the skin placeholder) are listed, not drawn.
This is the stand-in for every test of the page step: on it every body check must pass; a check that fails on it is a fault of the check or the page."""
import os, pickle, sys
refs, tag, out = sys.argv[1:4]
std = pickle.load(open(os.path.join(refs, 'std_parts-%s.pkl' % tag), 'rb')); body = {}; skipped = []
for x in std:
    if x.get('V') is None or x.get('F') is None: skipped.append(x['name']); continue
    body[x['name']] = {'V': x['V'], 'F': x['F'], 'cat': x['cat'], 'status': 'with the body', 'size': 'reference'}
pickle.dump(body, open(out, 'wb')); print('reference body %s: %d parts carried, %d without a mesh (%s)' % (tag, len(body), len(skipped), ', '.join(skipped[:5])))
