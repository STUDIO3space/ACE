#!/usr/bin/env python3
# © 2026 Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3. License: ACE LICENSE, source available (see LICENSE).
"""build.py: one source -> out/ace (program), out/installs/* (chatbot packages), out/version.json. Run: python3 src/build.py [--version X]"""
import base64, hashlib, json, os, shutil, sys, zipfile
SRC = os.path.dirname(os.path.abspath(__file__)); ROOT = os.path.dirname(SRC); OUT = os.path.join(ROOT, "out")
VERSION = sys.argv[sys.argv.index("--version") + 1] if "--version" in sys.argv else "1.0.0"

def read(name, mode="r"):
    with open(os.path.join(SRC, name), mode, **({} if "b" in mode else {"encoding": "utf-8", "newline": ""})) as f:
        return f.read()

def write(path, text, exe=False):
    os.makedirs(os.path.dirname(path), exist_ok=True)
    with open(path, "wb") as f:
        f.write(text if isinstance(text, bytes) else text.encode("utf-8"))
    if exe:
        os.chmod(path, 0o755)

howto = read("howto.md").replace("@VERSION@", VERSION)
adapters = [json.loads(read(os.path.join("adapters", n))) for n in sorted(os.listdir(os.path.join(SRC, "adapters")))]
assets = {"vitals": read("vitals.js", "rb"), "font": read("font/ebgaramond-latin.woff2", "rb"),
          "howto": howto.encode(), "place": read("place.py", "rb"), "adapters": json.dumps(adapters).encode()}
block = "ASSETS = {\n" + "".join('    "%s": "%s",\n' % (k, base64.b64encode(v).decode()) for k, v in assets.items()) + "}"
program = read("ace_main.py").replace("ASSETS = {}  # @ASSETS@", block).replace('VERSION = "@VERSION@"', 'VERSION = "%s"' % VERSION)
starters = {"ace.command": read("ace.command"), "ace.bat": read("ace.bat", "rb")}
settings = json.dumps({"version_url": "", "viewer": ""}, indent=1) + "\n"

def program_into(folder):
    write(os.path.join(folder, "ace.py"), program, True)
    for n, t in starters.items():
        write(os.path.join(folder, n), t, n.endswith(".command"))
    keep = os.path.join(folder, "settings.json")
    if not os.path.exists(keep):
        write(keep, settings)

ace = os.path.join(OUT, "ace")
program_into(ace)
write(os.path.join(ace, "HOW-TO-USE.md"), howto)
write(os.path.join(ace, "vitals.js"), assets["vitals"])
write(os.path.join(ace, "place.py"), assets["place"])
write(os.path.join(ace, "ebgaramond-latin.woff2"), assets["font"])
write(os.path.join(ace, "EBGaramond-OFL.txt"), read("font/OFL.txt", "rb"))
write(os.path.join(OUT, "version.json"), json.dumps({"version": VERSION, "url": "ace/ace.py",
      "sha256": hashlib.sha256(program.encode()).hexdigest()}, indent=1) + "\n")

# ---- chatbot packages, all from one instruction text
DESC = ("Bring a person's medical scans (DICOM files, folder, ZIP, disc, portal download or screenshots) into one local "
        "folder the ACE viewer opens, on Mac or Windows. Use when someone wants to load, upload or import their MRI, CT or "
        "X-ray for ACE. For education only, not medical advice.")
BODY = """# ACE intake

Help the person bring their scans in with the program `ace.py`. For education only. Not medical advice; never read, judge or diagnose a scan.

## Rules
- Never ask for, accept or repeat a password, sign-in code, cookie or token. The person signs in themselves, in their own browser.
- Never go around a block on a website. Use only the site's own download button or viewer, only for the person's own studies.
- Do not ask them to paste or upload scans, screenshots or report text into the chat. The program runs on their computer and keeps them there.
- Never publish or send the output folders.

## Steps
{run}

The current instructions always come from the program itself: `python ace.py --howto`. Follow that text if it differs from this one.

{howto}
"""
RUN_LOCAL = ("1. If you can run commands on the person's own computer, run `python3 ace.py` (Windows: `py -3 ace.py`) from this skill's `{where}` folder; "
             "it opens the intake page. With files already named: `python3 ace.py PATH --no-window`, and pass on its report.\n"
             "2. If it prints `VITALS NEEDED`, run `python3 ace.py PATH` (without `--no-window`) so the person fills the small window themselves.")
RUN_CHAT = ("1. You cannot reach the person's computer from here. Give them these steps: get the `ace` folder (ace.py, ace.command, ace.bat), "
            "double click `ace.command` on a Mac or `ace.bat` on Windows, and follow the page.\n2. Help them read `report.txt` if they paste only the lines about missing tags or damaged files.")
def skill(run):
    return "---\nname: ace-intake\ndescription: %s\n---\n\n%s" % (DESC, BODY.format(run=run, howto=howto.split("\n", 1)[1].strip()))

CHECKED = "Checked against the official page on 2026-12-27; menus change."
TARGETS = {
 "claude": ("Claude", "**Claude Code** (runs the program for you): copy the folder `ace-intake` to `~/.claude/skills/`.\n"
            "**claude.ai**: turn on code execution, then upload `ace-intake.zip` as a skill (Customize, Skills, or Plugins, Add). It can explain the steps but cannot reach your computer.\n"
            "Sources: https://code.claude.com/docs/en/skills , https://support.claude.com/en/articles/12512180-use-skills-in-claude"),
 "chatgpt": ("ChatGPT", "**ChatGPT Skills** (Business, Enterprise, Healthcare, Edu): Plugins, Skills, Add, Upload from your computer: `ace-intake.zip`.\n"
             "**Codex** (ChatGPT desktop app or CLI, runs on your computer): copy the folder `ace-intake` to `~/.agents/skills/`.\n"
             "Custom GPTs were retired for most accounts, so none is made.\n"
             "Sources: https://help.openai.com/en/articles/20001066-skills-in-chatgpt , https://learn.chatgpt.com/docs/build-skills , https://help.openai.com/en/articles/8554397-creating-a-gpt"),
 "gemini": ("Gemini", "**Gemini app**: Skills page, Create, Upload `ace-intake.zip`. It explains the steps; it does not run the program on your computer.\n"
            "**Gemini CLI**: `gemini extensions install <path to the gemini-cli folder here>`.\n"
            "**Antigravity**: copy the folder `ace-intake` to `~/.gemini/config/skills/` or `~/.agents/skills/`.\n"
            "Sources: https://support.google.com/gemini/answer/17094296 , https://geminicli.com/docs/extensions/reference/ , https://antigravity.google/docs/skills"),
}
for key, (name, install) in TARGETS.items():
    base = os.path.join(OUT, "installs", key)
    folder = os.path.join(base, "ace-intake")
    program_into(os.path.join(folder, "scripts"))
    write(os.path.join(folder, "SKILL.md"), skill(RUN_LOCAL.format(where="scripts")))
    use = "# Install for %s\n\n%s\n\n%s\n\nThen say: \"help me bring in my scans with ACE\".\n\n%s" % (name, install, CHECKED, howto)
    write(os.path.join(folder, "HOW-TO-USE.md"), use)
    write(os.path.join(base, "HOW-TO-USE.md"), use)
    if key == "gemini":
        ext = os.path.join(base, "gemini-cli")
        write(os.path.join(ext, "gemini-extension.json"), json.dumps({"name": "ace-intake", "version": VERSION}, indent=1) + "\n")
        write(os.path.join(ext, "skills", "ace-intake", "SKILL.md"), skill(RUN_LOCAL.format(where="scripts")))
        program_into(os.path.join(ext, "skills", "ace-intake", "scripts"))
        write(os.path.join(ext, "HOW-TO-USE.md"), use)
    with zipfile.ZipFile(os.path.join(base, "ace-intake.zip"), "w", zipfile.ZIP_DEFLATED) as z:
        for root, _, files in os.walk(folder):
            for f in sorted(files):
                p = os.path.join(root, f)
                # chat apps get instructions that do not claim to run anything on the person's computer
                data = skill(RUN_CHAT).encode() if f == "SKILL.md" and key == "gemini" else open(p, "rb").read()
                z.writestr(os.path.relpath(p, base).replace(os.sep, "/"), data)
anyd = os.path.join(OUT, "installs", "any")
program_into(anyd)
write(os.path.join(anyd, "AGENTS.md"), BODY.format(run=RUN_LOCAL.replace("this skill's `{where}`", "this").format(where=""), howto=howto.split("\n", 1)[1].strip()))
write(os.path.join(anyd, "README.md"), howto)
write(os.path.join(anyd, "HOW-TO-USE.md"), "# Install for any other assistant\n\nPut this folder where the assistant works. Tools that read AGENTS.md (https://agents.md/) pick up `AGENTS.md`; for others, paste it in as instructions.\n\n" + howto)
write(os.path.join(OUT, "LICENSE-NOTE.txt"), "No license is chosen yet; that is Jamie Moshe Straz's choice. Until then all rights reserved.\n"
      "Credit: Jamie Moshe Straz, AIA. Jamie Straz Architecture, LLC, d/b/a Studio 3.\nEB Garamond: SIL Open Font License (ace/EBGaramond-OFL.txt). pydicom: MIT, not included.\n")
print("built", VERSION, "ace.py", len(program), "bytes")
