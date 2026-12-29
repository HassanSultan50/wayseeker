#!/usr/bin/env python3
"""Build the PDF of a CV or a letter from its LaTeX file (Rules 78, 82, 100), the same way on Windows, macOS and Linux.

    python scripts/build_pdf.py cvs/<company>/<role>/cv.tex
    python scripts/build_pdf.py cvs/<company>/<role>/cv.tex cvs/<company>/<role>/cover_letter.tex
    python scripts/build_pdf.py <file.tex> --install-missing      (adds missing LaTeX packages with tlmgr and builds again;
                                                                   MiKTeX always adds them by itself)

Prints PAGE_COUNT=<n> and OVERFULL=<n>: the pages, and the lines that run past the margin, each with its place in the
file. Both PDFs of a pack also get their named copy (Rule 78), always identical to the last byte. LaTeX works in a
temporary folder, so no helper files stay behind and a failed build leaves the old PDF alone. The same text always gives
the same file: building an unchanged CV again does not void its approval.

pdflatex is looked for in the folder the installer noted ("latex" in state/setup.json), then on the PATH, then in the usual
folders of MiKTeX, TinyTeX, TeX Live and MacTeX, so a terminal that was opened before the installation finds it too. A file whose
first lines say "% !TEX program = xelatex" (or lualatex) is built with that program, for alphabets pdflatex cannot print.
Exit 0: built. Exit 1: not built, with the reason and the next step. Exit 2: the command was not understood.
"""
import argparse
import os
import re
import shutil
import subprocess
import sys
import tempfile
import time
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "lib"))
import packs  # noqa: E402
import paths  # noqa: E402
import safe_json  # noqa: E402
import settings  # noqa: E402

ENGINES = ("pdflatex", "xelatex", "lualatex")
HELPERS = (".aux", ".log", ".out", ".toc", ".fls", ".fdb_latexmk", ".synctex.gz")
OTHER_FILES = re.compile(r"\\(?:input|include|includegraphics)\s*(?:\[[^\]]*\])?\s*\{(?!glyphtounicode)")
TIMEOUT = 900          # seconds for one pass: the first build with MiKTeX fetches its packages
OVERFULL_FROM = 1.0    # points; less than that nobody can see
INSTALLER = {"nt": "scripts/setup/install_windows.ps1", "darwin": "scripts/setup/install_mac.sh"}

# Files whose LaTeX package has another name.
PACKAGE_OF = {"array": "tools", "tabularx": "tools", "multicol": "tools", "longtable": "tools", "verbatim": "tools", "calc": "tools",
              "color": "graphics", "graphicx": "graphics", "fullpage": "preprint", "lmodern": "lm", "glyphtounicode": "pdftex",
              "fontspec": "fontspec", "tgheros": "tex-gyre", "tgtermes": "tex-gyre", "tgpagella": "tex-gyre", "helvet": "psnfss",
              "mathptmx": "psnfss", "ragged2e": "ragged2e", "titletoc": "titlesec"}
HINTS = ((r"Misplaced alignment tab", r"write \& for the sign &"),
         (r"Missing \$ inserted", r"write \_ for _, \^{} for ^ and \$ for $"),
         (r"Illegal parameter number|macro parameter character", r"write \# for #"),
         (r"Undefined control sequence", "the command after the \\ is not known: spell it as in the template"),
         (r"Runaway argument|Paragraph ended before|File ended while scanning|Extra \}|Missing \} inserted|Too many \}", "a brace { or } is missing or too many"),
         (r"There's no line here to end", r"take out the \\ after the empty line"),
         (r"Unicode character", 'pdflatex cannot print this letter: write it another way, or make "% !TEX program = xelatex" the first line'),
         (r"Environment .* undefined", "this environment does not exist in the template: check its spelling"),
         (r"Emergency stop|\\end\{document\}", r"the file needs \begin{document} and \end{document}"))


# --- finding LaTeX -------------------------------------------------------------------------------

def usual_places(system: str = None, env=None, home=None) -> list:
    """The program folders of every common LaTeX distribution on this computer, newest first."""
    system, env, home = system or ("nt" if os.name == "nt" else sys.platform), os.environ if env is None else env, Path(home or Path.home())
    out = []

    def add(base, *patterns):
        """The folders below `base` that match a pattern, or `base` itself when there is no pattern."""
        if base and Path(base).is_dir():
            for found in [sorted(Path(base).glob(pattern), reverse=True) for pattern in patterns] or [[Path(base)]]:
                out.extend(p for p in found if p.is_dir() and p not in out)
    if system == "nt":
        local = env.get("LOCALAPPDATA")
        for base in (Path(local) / "Programs" if local else None, env.get("ProgramW6432"), env.get("ProgramFiles"), env.get("ProgramFiles(x86)")):
            add(base, "MiKTeX*/miktex/bin/x64", "MiKTeX*/miktex/bin/*", "MiKTeX*/miktex/bin")
        for base in (env.get("APPDATA"), env.get("ProgramData"), local):   # TinyTeX avoids a user folder with accents
            add(base, "TinyTeX/bin/*")
        add((env.get("SystemDrive") or "C:") + "\\texlive", "*/bin/*")
        return out
    add("/Library/TeX", "texbin")
    add(home / "Library" / "TinyTeX", "bin/*")
    add(home / ".TinyTeX", "bin/*")
    for base in ("/usr/local/texlive", "/opt/texlive", home / "texlive"):
        add(base, "*/bin/*")
    for folder in ("/opt/homebrew/bin", "/usr/local/bin", "/opt/local/bin", home / ".local" / "bin", home / "bin"):
        add(folder)
    return out


def noted_place():
    """The LaTeX folder the installer wrote into state/setup.json, for a computer whose other LaTeX cannot build the templates."""
    try:
        setup = safe_json.load(paths.SETUP, {})
    except paths.PipelineError:
        return None
    folder = Path(str(setup.get("latex") or "")).expanduser() if isinstance(setup, dict) and setup.get("latex") else None
    return folder if folder and folder.is_dir() else None


def find_program(name: str, places=None):
    """The full path of a LaTeX program: from the folder the installer noted, the PATH, or the usual places; None when it is nowhere."""
    def inside(folder):
        return next((folder / file for file in (f"{name}.exe", f"{name}.bat", name) if (folder / file).is_file()), None)
    noted = noted_place()
    found = inside(noted) if noted else None
    if found:
        return found
    found = shutil.which(name)
    if found:
        return Path(found)
    return next((f for f in map(inside, usual_places() if places is None else places) if f), None)


def version(engine: Path) -> str:
    """The first line of `pdflatex --version`: it names the distribution."""
    try:
        out = subprocess.run([str(engine), "--version"], stdin=subprocess.DEVNULL, capture_output=True, timeout=120)
    except (OSError, subprocess.TimeoutExpired):
        return ""
    return (out.stdout.decode("utf-8", "replace").splitlines() or [""])[0].strip()


def no_latex(name: str) -> str:
    script = INSTALLER.get("nt" if os.name == "nt" else sys.platform, "scripts/setup/install_linux.sh")
    return (f"LaTeX is not installed on this computer ({name} was not found), so no PDF can be built. It belongs to the setup: "
            f"say \"continue the setup\", or run {script}")


# --- reading what LaTeX says -----------------------------------------------------------------------

def missing_package(log: str):
    """(file, package) when LaTeX stopped because a package or a font is not installed."""
    m = re.search(r"File [`'\"]([^`'\"\n]+)['\"] not found", log) or re.search(r"I can't find file [`'\"]([^`'\"\n]+)['\"]", log)
    if m:
        file = m.group(1).strip()
        stem, _, kind = file.rsplit("/", 1)[-1].partition(".")
        return (file, PACKAGE_OF.get(stem, stem)) if kind in ("", "sty", "cls", "tex", "ldf", "def", "fd", "enc", "cfg", "clo") else None
    m = re.search(r"Unknown option [`'\"](\w+)['\"].{0,200}?language definition file", log, re.S) or re.search(r"(\w+)\.ldf (?:was )?not found", log)
    if m:
        return m.group(1) + ".ldf", {"ngerman": "babel-german", "german": "babel-german", "portuguese": "babel-portuges", "brazil": "babel-portuges",
                                     "french": "babel-french"}.get(m.group(1), "babel-" + m.group(1))
    m = re.search(r"Font \S+?=(\S+).{0,60}?not load(?:able|ed): Metric", log, re.S) or re.search(r"\(file ([\w-]+)\): Font \S+ at \d+ not found", log)
    if m:
        name = m.group(1)
        package = "lm" if re.match(r"(ec-|rm-|t1-|ts1-)?lm", name) else "ec" if re.match(r"ec|tc", name) else "cm-super" if re.match(r"sf|tcrm", name) else name
        return name, package
    return None


def how_to_add(package: str, file: str, engine: Path, dist: str) -> str:
    """The command that adds a missing package to this LaTeX."""
    if "MiKTeX" in dist:
        return (f"MiKTeX adds it by itself when the internet connection works; build again, or add it by hand: "
                f"miktex packages install {package}")
    if "Debian" in dist or "Ubuntu" in dist:
        return "sudo apt install texlive-latex-extra texlive-fonts-recommended texlive-lang-all lmodern"
    if "Arch" in dist:
        return "sudo pacman -S texlive-latexextra texlive-fontsrecommended texlive-langeuropean"
    tlmgr = find_tlmgr(engine)
    if tlmgr is None:
        name = file if "." in file else file + ".sty"
        return f"sudo dnf install 'tex({name})'" if shutil.which("dnf") else f"tlmgr install {package}"
    sudo = "" if os.name == "nt" or os.access(tlmgr.resolve().parent, os.W_OK) else "sudo "
    return (f"{sudo}tlmgr install {package}   (tlmgr is {tlmgr}; or: python scripts/build_pdf.py <file.tex> --install-missing). "
            f"If no package has that name: tlmgr search --global --file /{file}")


def find_tlmgr(engine: Path):
    for name in ("tlmgr.bat", "tlmgr"):
        if (engine.parent / name).is_file():
            return engine.parent / name
    return find_program("tlmgr")


def errors(log: str, source: list) -> list:
    """The first error of the log in plain words, with the line of the .tex file."""
    lines = log.splitlines()
    i = next((n for n, line in enumerate(lines) if line.startswith("!")), None)
    if i is None:
        return ["LaTeX stopped without an error message"]
    text = lines[i][1:].strip()
    out = [f"LaTeX says: {text}"]
    at = next((m for m in (re.match(r"l\.(\d+)\s?(.*)", line) for line in lines[i:i + 40]) if m), None)
    if at:
        n = int(at.group(1))
        shown = source[n - 1].strip()[:160] if 0 < n <= len(source) else at.group(2)
        out.append(f"line {n}: {shown}")
    around = "\n".join(lines[max(0, i - 4):i + 12])
    hint = next((h for pattern, h in HINTS if re.search(pattern, text)), None) or next((h for pattern, h in HINTS if re.search(pattern, around)), None)
    if hint:
        out.append(f"what helps: {hint}")
    return out


def overfull(log: str, source: list) -> list:
    """Every line that runs past the margin: how far, and where it stands in the .tex file."""
    out = []
    for m in re.finditer(r"Overfull \\([hv])box \((\d+(?:\.\d+)?)pt too (?:wide|high)\)([^\n]*)", log):
        size = float(m.group(2))
        if size < OVERFULL_FROM:
            continue
        at = re.search(r"at lines? (\d+)(?:--(\d+))?", m.group(3))
        if m.group(1) == "v":
            out.append(f"{size:.0f} pt past the bottom of the page")
        elif at:
            first, last = int(at.group(1)), int(at.group(2) or at.group(1))
            text = " ".join(line.strip() for line in source[first - 1:last])[:110]
            out.append(f"{size:.0f} pt past the margin, line {first}{'' if last == first else f' to {last}'}: {text}")
        else:
            out.append(f"{size:.0f} pt past the margin")
    return out


def hidden_text(source: list) -> list:
    """Percent signs written without a backslash: LaTeX takes the rest of the line for a comment and drops it silently."""
    start = next((n for n, line in enumerate(source) if "\\begin{document}" in line), 0)
    return [f"line {n}: {line.strip()[:120]}" for n, line in enumerate(source, 1) if n > start and re.search(r"\d ?(?<!\\)%", line.split("\\url{")[0])
            and not line.lstrip().startswith("%")]


# --- building -----------------------------------------------------------------------------------------

def wanted_engine(source: list) -> str:
    m = next((m for m in (re.match(r"%\s*!\s*TEX\s+(?:TS-)?program\s*=\s*(\w+)", line, re.I) for line in source[:20]) if m), None)
    return m.group(1).lower() if m and m.group(1).lower() in ENGINES else ENGINES[0]


def run_pass(engine: Path, dist: str, folder: Path, source_dir: Path, name: str, epoch: int) -> tuple:
    """One run of LaTeX in the temporary folder: (finished without an error, log)."""
    command = [str(engine), "-interaction=nonstopmode", "-halt-on-error"] + (["--enable-installer"] if "MiKTeX" in dist else []) + [name]
    env = dict(os.environ, max_print_line="10000", SOURCE_DATE_EPOCH=str(epoch),
               PATH=os.pathsep.join([str(engine.parent), os.environ.get("PATH", "")]),   # LaTeX starts helpers of its own
               TEXINPUTS=os.pathsep.join([".", str(source_dir), os.environ.get("TEXINPUTS", "")]))
    try:
        done = subprocess.run(command, cwd=folder, env=env, stdin=subprocess.DEVNULL, capture_output=True, timeout=TIMEOUT)
    except subprocess.TimeoutExpired as e:
        raise paths.PipelineError(f"LaTeX was still busy after {TIMEOUT // 60} minutes and was stopped. With MiKTeX the first build fetches packages: "
                                  "check the internet connection and run the command again") from e
    except OSError as e:
        raise paths.PipelineError(f"{engine} cannot be started ({e}); run the setup again") from e
    log = folder / (Path(name).stem + ".log")
    text = log.read_bytes().decode("utf-8", "replace") if log.exists() else done.stdout.decode("utf-8", "replace")
    return done.returncode == 0, text.replace("\r\n", "\n")


def add_packages(engine: Path, dist: str, package: str) -> str:
    """Install one package with tlmgr; "" when that worked, else what went wrong."""
    tlmgr = find_tlmgr(engine)
    if tlmgr is None or "MiKTeX" in dist:
        return "there is no tlmgr for this LaTeX"
    if os.name != "nt" and not os.access(tlmgr.resolve().parent, os.W_OK):
        return "this LaTeX belongs to the administrator of the computer"
    try:
        done = subprocess.run([str(tlmgr), "install", package], stdin=subprocess.DEVNULL, capture_output=True, timeout=TIMEOUT)
    except (OSError, subprocess.TimeoutExpired) as e:
        return str(e)
    said = (done.stdout + done.stderr).decode("utf-8", "replace").strip()
    return "" if done.returncode == 0 and "not present in" not in said else (said.splitlines() or ["no message"])[-1]


def place(data: bytes, target: Path) -> None:
    """Swap the finished PDF in with one step; a viewer that keeps the old one open is named."""
    part = target.with_name(f".{target.name}.part")
    try:
        part.write_bytes(data)
        for attempt in range(40):
            try:
                os.replace(part, target)
                return
            except PermissionError:
                if attempt == 39:
                    raise
                time.sleep(0.05)
    except PermissionError as e:
        raise paths.PipelineError(f"{paths.rel(target)} is open in another program (a PDF viewer); close it there and run the command again") from e
    finally:
        if part.exists():
            part.unlink()


def build(tex, install_missing: bool = False) -> dict:
    """Build one file. {"ok", "pdf", "pages", "overfull", "copies", "problem"}; nothing is printed here. A PDF that shows this
    text already stays as it is, and a text that is built again keeps the time of its first build: both give the same file."""
    tex = Path(tex)
    raw = tex.read_bytes()
    source = paths.decode(raw).split("\n")
    hidden = hidden_text(source)
    if hidden:
        return {"ok": False, "problem": ["a percent sign without a backslash hides the rest of its line; write \\% instead", *hidden]}
    target, tex_hash = tex.with_suffix(".pdf"), packs.sha(tex)
    record = paths.rel(target)
    known = safe_json.load(paths.BUILDS, {}).get(record) or {}
    if known.get("tex_sha256") == tex_hash and target.is_file() and known.get("pdf_sha256") == packs.sha(target) and not OTHER_FILES.search("\n".join(source)):
        return {"ok": True, "pdf": target, "pages": known["pages"], "overfull": known["overfull"], "copies": named_copies(target, target.read_bytes()),
                "added": [], "unchanged": True}
    epoch = int(known.get("epoch") or 0) if known.get("tex_sha256") == tex_hash else 0
    epoch = epoch or int(time.time())
    name = wanted_engine(source)
    engine = find_program(name)
    if engine is None:
        return {"ok": False, "problem": [no_latex(name)]}
    dist, added = version(engine), []
    while True:
        with tempfile.TemporaryDirectory(prefix="wayseeker-", ignore_cleanup_errors=True) as tmp:
            folder = Path(tmp)
            (folder / tex.name).write_bytes(raw)
            for n in range(3):
                ok, log = run_pass(engine, dist, folder, tex.parent, tex.name, epoch)
                if not ok or (n >= 1 and "Rerun to get" not in log and "Rerun LaTeX" not in log):
                    break
            pdf = folder / target.name
            data = pdf.read_bytes() if ok and pdf.exists() else None
        if data is not None:
            break
        gap = missing_package(log)
        if gap and install_missing and gap[1] not in added and len(added) < 25:
            trouble = add_packages(engine, dist, gap[1])
            added.append(gap[1])
            if not trouble:
                continue
            return {"ok": False, "problem": [f"the LaTeX package {gap[1]} is missing and could not be added: {trouble}",
                                             "what helps: " + how_to_add(gap[1], gap[0], engine, dist)]}
        if gap:
            return {"ok": False, "problem": [f"the LaTeX package {gap[1]} is missing (LaTeX looked for {gap[0]})",
                                             "what helps: " + how_to_add(gap[1], gap[0], engine, dist)]}
        return {"ok": False, "problem": errors(log, source)}
    lost = sorted(set(re.findall(r"Missing character: There is no (\S+)", log)))
    if lost:
        return {"ok": False, "problem": [f"the font has no letter for: {' '.join(lost)}; they would be missing in the PDF. Take a font that has them"]}
    m = re.search(r"Output written on .*?\((\d+) pages?", log, re.S)
    runs_over = overfull(log, source)
    place(data, target)
    for suffix in HELPERS:   # left behind by somebody who called LaTeX by hand
        helper = tex.with_name(tex.stem + suffix)
        if helper.exists():
            helper.unlink()
    result = {"ok": True, "pdf": target, "pages": int(m.group(1)) if m else 0, "overfull": runs_over, "copies": named_copies(target, data), "added": added}
    if paths.CVS.resolve() in target.resolve().parents:
        with safe_json.locked(paths.BUILDS):
            builds = safe_json.load(paths.BUILDS, {})
            builds[record] = {"tex_sha256": tex_hash, "pdf_sha256": packs.sha(target), "pages": result["pages"], "overfull": runs_over,
                              "epoch": epoch, "built_at": settings.now_iso(), "with": dist}
            safe_json.atomic_save(paths.BUILDS, builds)
    return result


def named_copies(target: Path, data: bytes) -> list:
    """Refresh the named copies of a pack's cv.pdf or cover_letter.pdf, or make the first one (Rule 78)."""
    if target.name not in (packs.CV, packs.LETTER) or paths.CVS.resolve() not in target.resolve().parents or not settings.file_name():
        return []
    there = packs.copies(target.parent, target.name) or [target.parent / packs.copy_name(target.parent, target.name)]
    for copy in there:
        place(data, copy)
    return there


def limit_of(target: Path) -> int:
    return settings.cv_max_pages() if target.name == packs.CV else 1


def main(argv) -> int:
    ap = argparse.ArgumentParser(prog="build_pdf.py", description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("files", nargs="+", metavar="file.tex")
    ap.add_argument("--install-missing", action="store_true", help="add missing LaTeX packages with tlmgr, then build again")
    a = ap.parse_args(argv)
    failed = 0
    for name in a.files:
        tex = paths.locate(name)
        if tex.suffix.lower() != ".tex" or not tex.is_file():
            print(f"NOT BUILT: {name} " + ("does not exist" if tex.suffix.lower() == ".tex" else "is not a .tex file"))
            failed += 1
            continue
        r = build(tex, a.install_missing)
        if not r["ok"]:
            print(f"NOT BUILT: {paths.rel(tex)}: " + "\n  ".join(r["problem"]))
            failed += 1
            continue
        print(f"{'unchanged, it shows this text already' if r.get('unchanged') else 'built'}: {paths.rel(r['pdf'])}")
        print(f"PAGE_COUNT={r['pages']}")
        print(f"OVERFULL={len(r['overfull'])}")
        for place_ in r["overfull"]:
            print(f"  {place_}")
        for copy in r["copies"]:
            print(f"NAMED_COPY={paths.rel(copy)}")
        if r["added"]:
            print("LaTeX packages added: " + ", ".join(r["added"]))
        if r["pdf"].name in (packs.CV, packs.LETTER) and r["pages"] > limit_of(r["pdf"]):
            print(f"NOTE: {r['pages']} pages, but the limit is {limit_of(r['pdf'])} (Rule 100): cut the weakest lines, never the font or the margins")
        if r["overfull"]:
            print("NOTE: lines run past the margin: shorten them, or break a long address")
    return 1 if failed else 0


if __name__ == "__main__":
    paths.run(main)
