# Contributing to ACE

Welcome. Three easy ways to help, none needs the others.

## 1. Add a segmentation tool (plug-in)
A plug-in is one Python class with a name, version, **licence of the code and of the weights**, and what it finds. See `docs/PLUGINS.md`.
Rules: read the LICENSE at the source for code AND weights and write what it says. Only tools whose license allows ACE to use them may be `default = True`.
Non-commercial tools may exist as optional plug-ins the user installs; they are never bundled or installed by ACE.

## 2. Add a reference database (a source file)
A source is one small JSON file (`docs/SOURCE-FORMAT.md`): where the data lives, its licence, which columns hold sex, age, height and the number.
ACE never copies the data into this repository; the user's program downloads it from the source.

## 3. Add a way to bring in files (intake)
Subclass `Intake` in `src/ace/intake/`. It returns plain records. Drop every name before you return.

## The wall (please read)
This repository holds code and docs only (the public sets are links, see MATERIALS.md). Never commit a scan, mesh, measurement, name, age, path,
computer name or address of a real person, also not in tests, comments, examples or screenshots.
Run `python tests/no_private.py` before every commit (`python tools/install-hooks.py` makes git do it for you).
Test data is made up in the test (see `tests/test_chain.py` and `app/tests/make_stack.py`). Public sets are never copied in: add them to `materials.json` (name, official page, license, credit, size, checksum) and they are fetched from the official place.
You can keep your own list of words to block (names, machine names) in `~/.ace-denylist.txt`; it is read by the test and never committed.

## Tone
Plain words. Not a medical device, no diagnosis. A difference is only a difference if it is bigger than the error.

## Run the tests
`pip install -e .[test]` then `python -m pytest tests -q`. The full chain on a public scan: `ace materials get spine-generic-single`, then `python tests/chain_sample.py`.
