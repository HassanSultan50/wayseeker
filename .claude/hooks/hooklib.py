"""What the hooks share: read the call, answer it, understand paths and shell commands on every system.

Claude Code starts a hook before (or after) one of its actions and gives it the call as JSON on standard input. The
answer is the exit code: 0 lets the action happen, 2 stops it, and the text on standard error tells Claude why. A hook
may also answer with JSON on standard output: a question for the person, or a warning.

Nothing here prints personal data, opens a network connection or changes a file of the person. Standard library only.
"""
from __future__ import annotations

import json
import ntpath
import os
import posixpath
import re
import subprocess
import sys
import time
from pathlib import Path
from urllib.parse import unquote, urlparse

CODE = Path(__file__).resolve().parents[2]                                      # where the programs are
ROOT = Path(os.environ.get("WAYSEEKER_ROOT") or CODE).expanduser().resolve()   # where the person's files are; only a test makes them differ
WINDOWS = os.name == "nt"
SHELLS = ("Bash", "PowerShell", "Monitor")
DOCUMENTS = (".pdf", ".docx", ".doc", ".odt", ".rtf", ".pages")
BROWSER_CONTEXT = ROOT / "state" / ".browser_context.json"


# --- answers --------------------------------------------------------------------------------------

def block(text: str):
    """Stop the action. Claude reads the text, so it says what to do instead."""
    print(f"BLOCKED: {text}", file=sys.stderr)
    sys.exit(2)


def warn(text: str):
    """Let the action happen and show the person one line."""
    print(json.dumps({"systemMessage": f"Wayseeker: {text}"}))
    sys.exit(0)


def ask(text: str):
    """Let the person decide. In a scheduled run nobody is there, so the action is stopped."""
    if scheduled():
        block(f"{text} This is a scheduled run and nobody can decide it now. Leave it, and note it in state/needs-user-review.md.")
    print(json.dumps({"hookSpecificOutput": {"hookEventName": "PreToolUse", "permissionDecision": "ask",
                                             "permissionDecisionReason": f"Wayseeker: {text}"}}))
    sys.exit(0)


def run_hook(main, closed: bool) -> None:
    """Start a hook. When the hook itself breaks, a gate (closed=True) stops the action, any other hook lets it
    happen and says so: a broken helper must not send something, and must not lock the person out either."""
    for stream in (sys.stdout, sys.stderr):
        if hasattr(stream, "reconfigure"):
            try:
                stream.reconfigure(encoding="utf-8", errors="replace")
            except (ValueError, OSError):
                pass
    name = Path(sys.argv[0]).name
    try:
        data = json.loads(sys.stdin.buffer.read().decode("utf-8-sig", "replace") or "{}")
        if not isinstance(data, dict):
            raise ValueError("the call is not an object")
        main(data)
    except SystemExit:
        raise
    except BaseException as e:  # noqa: BLE001  whatever broke, the answer below is the safe one
        where = f"{name}, {type(e).__name__}"
        if closed:
            block(f"the safety check could not finish ({where}), so this step is stopped to be on the safe side. "
                  "Run: python scripts/doctor.py")
        warn(f"a check could not finish ({where}) and was skipped. Run: python scripts/doctor.py")
    sys.exit(0)


def tool_of(data: dict):
    """(name of the tool, its input as a dict)."""
    inp = data.get("tool_input")
    return str(data.get("tool_name") or ""), inp if isinstance(inp, dict) else {}


def strings(value):
    """Every text inside a value, however deep."""
    if isinstance(value, str):
        yield value
    elif isinstance(value, dict):
        for v in value.values():
            yield from strings(v)
    elif isinstance(value, (list, tuple)):
        for v in value:
            yield from strings(v)


# --- the state of the pipeline --------------------------------------------------------------------

def read_json(path: Path, default):
    try:
        value = json.loads(Path(path).read_text(encoding="utf-8-sig"))
    except (OSError, ValueError):
        return default
    return value if isinstance(value, type(default)) else default


def scheduled() -> bool:
    """True inside a scheduled run: day_queue.py wrote state/run.json, or the variable is set."""
    if os.environ.get("WAYSEEKER_SCHEDULED") == "1":
        return True
    run = read_json(ROOT / "state" / "run.json", {})
    if run.get("kind") != "scheduled" or run.get("ended_at"):
        return False
    return epoch(run.get("expires_at"), epoch(run.get("started_at"), 0) + 6 * 3600) > time.time()


def epoch(value, default: float = 0.0) -> float:
    """Seconds since 1970 of a time as the scripts write it."""
    from datetime import datetime, timezone
    try:
        t = datetime.fromisoformat(str(value or "").strip().replace("Z", "+00:00"))
    except ValueError:
        return default
    return (t if t.tzinfo else t.replace(tzinfo=timezone.utc)).timestamp()


def setup_step_done(number: int) -> bool:
    """Whether step n of the setup is finished (state/setup.json, written by scripts/setup/progress.py)."""
    steps = read_json(ROOT / "state" / "setup.json", {}).get("steps")
    entry = steps.get(str(number)) if isinstance(steps, dict) else None
    status = entry.get("status") if isinstance(entry, dict) else entry
    return status in ("done", "skipped")


def script(*parts, stdin: str = None, timeout: int = 45):
    """Run one of the pipeline's own scripts: (exit code, what it said, in one line)."""
    env = dict(os.environ, PYTHONUTF8="1", PYTHONIOENCODING="utf-8", WAYSEEKER_ROOT=str(ROOT))
    r = subprocess.run([sys.executable, str(CODE / parts[0]), *map(str, parts[1:])], cwd=str(ROOT), env=env,
                       input=(stdin or "").encode("utf-8"), capture_output=True, timeout=timeout)
    said = (r.stdout + b"\n" + r.stderr).decode("utf-8", "replace").strip()
    return r.returncode, " ".join(said.split())


# --- paths ----------------------------------------------------------------------------------------

def clean_path(raw) -> str:
    """A path as a tool, a shell or a person wrote it, without quotes, file:// and shell variables."""
    s = str(raw).strip().strip("\"'").strip()
    if s.lower().startswith("file:"):
        s = unquote(urlparse(s).path)
        if re.match(r"/[A-Za-z]:", s):
            s = s[1:]
    home = os.path.expanduser("~")
    s = re.sub(r"^(?:~|\$HOME|\$\{HOME\}|\$env:USERPROFILE|\$\{env:USERPROFILE\}|%USERPROFILE%)(?=[/\\]|$)", lambda m: home, s, flags=re.I)
    s = re.sub(r"^(?:\$CLAUDE_PROJECT_DIR|\$\{CLAUDE_PROJECT_DIR\}|\$env:CLAUDE_PROJECT_DIR)(?=[/\\]|$)", lambda m: str(ROOT), s, flags=re.I)
    return s


def absolute(raw, cwd, windows: bool = WINDOWS) -> str:
    """One absolute spelling with forward slashes. On Windows C:\\x, c:/x and /c/x (Git Bash) are the same place."""
    s = clean_path(raw)
    if windows:
        m = re.match(r"/(?:cygdrive/)?([A-Za-z])(?=/|$)", s)
        if m:
            s = m.group(1) + ":/" + s[m.end():].lstrip("/")
        s = ntpath.normpath(ntpath.join(str(cwd), s)).replace("\\", "/")
        return re.sub(r"^//[?.]/", "", s)
    if "\\" in s and not os.path.exists(os.path.join(str(cwd), s)):
        s = s.replace("\\", "/")
    return posixpath.normpath(posixpath.join(str(cwd), s))


def inside(raw, cwd=None, root=None, windows: bool = WINDOWS):
    """The path from the Wayseeker folder, with forward slashes ("cvs/acme/tester/cv.pdf"), "." for the folder itself, or
    None when it lies outside. Links and short Windows names are followed when the file exists."""
    if not str(raw).strip():
        return None
    base = str(root or ROOT)
    tries = [absolute(raw, cwd or base, windows)]
    if root is None:
        tries.append(os.path.realpath(tries[0]).replace("\\", "/"))
    for b in dict.fromkeys((absolute(base, base, windows), os.path.realpath(base).replace("\\", "/") if root is None else "")):
        b = b.rstrip("/")
        for p in reversed(tries):
            if b and p.casefold() == b.casefold():
                return "."
            if b and p.casefold().startswith(b.casefold() + "/"):
                return p[len(b) + 1:]
    return None


def pack_of(rel):
    """("cvs/<company>/<role>", "<file>") for a path inside a pack, else None."""
    parts = (rel or "").split("/")
    if len(parts) >= 4 and parts[0].casefold() == "cvs" and all(parts[1:3]):
        return "/".join(["cvs", *parts[1:3]]), "/".join(parts[3:])
    return None


# --- the text of a file after an edit -------------------------------------------------------------

def current_text(path) -> str:
    try:
        return Path(path).read_bytes().decode("utf-8-sig", "replace").replace("\r\n", "\n")
    except OSError:
        return ""


def text_after(tool: str, inp: dict, before: str) -> str:
    """What the file holds once this Write or Edit has run."""
    if tool == "Write":
        return str(inp.get("content") or "").replace("\r\n", "\n")
    text = before
    edits = inp.get("edits") if isinstance(inp.get("edits"), list) else [inp]
    for e in edits:
        old, new = str(e.get("old_string") or "").replace("\r\n", "\n"), str(e.get("new_string") or "").replace("\r\n", "\n")
        if not old:
            text = new if not text else text + new
        else:
            text = text.replace(old, new) if e.get("replace_all") else text.replace(old, new, 1)
    return text


# --- shell commands -------------------------------------------------------------------------------

_HEREDOC = re.compile(r"(?<!<)<<(?!<)-?\s*(?P<q>[\"']?)(?P<tag>[A-Za-z_][\w-]*)(?P=q)(?P<rest>[^\n]*)\n(?P<body>.*?)(?:\n[ \t]*(?P=tag)[ \t]*(?=\n|$)|\Z)", re.S)


def without_heredocs(cmd: str):
    """(the command without the texts between << EOF and EOF, those texts)."""
    bodies = []

    def cut(m):
        bodies.append(m.group("body"))
        return m.group("rest") + "\n"
    return _HEREDOC.sub(cut, cmd), bodies


def words(cmd: str, powershell: bool = False) -> list:
    """The words and operators of a command, quotes taken away: [("word", "cp"), ("op", ">"), ...]. Good enough to
    find the files a command names; it is not a shell."""
    out, buf, quote, open_word, i, n = [], [], "", False, 0, len(cmd)
    escape = "`" if powershell else "\\"

    def flush():
        nonlocal open_word
        if buf or open_word:
            out.append(("word", "".join(buf)))
        buf.clear()
        open_word = False

    while i < n:
        c = cmd[i]
        if quote:
            if c == quote:
                if powershell and cmd[i + 1:i + 2] == quote:
                    buf.append(c)
                    i += 1
                else:
                    quote = ""
            elif c == escape and quote == '"' and i + 1 < n and (powershell or cmd[i + 1] in '"\\$`\n'):
                buf.append(cmd[i + 1])
                i += 1
            else:
                buf.append(c)
        elif powershell and c == "@" and cmd[i + 1:i + 2] in ("'", '"') and re.match(r"[ \t]*\r?\n", cmd[i + 2:]):
            end = cmd.find("\n" + cmd[i + 1] + "@", i)
            end = n if end < 0 else end
            out.append(("text", cmd[i + 2:end]))
            i = end + 2
        elif c in "\"'":
            quote, open_word = c, True
        elif c == escape and i + 1 < n:
            if cmd[i + 1] not in "\r\n":
                buf.append(cmd[i + 1])
            i += 1
        elif c in " \t\r":
            flush()
        elif c in "\n;|&<>()" or (c in "{}" and not buf and (c == "}" or powershell or cmd[i + 1:i + 2] in " \t\n")):
            if c in "<>" and buf and "".join(buf).isdigit():
                buf.clear()
            flush()
            j = i + 1
            while j < n and cmd[j] == c and c in "&|<>":
                j += 1
            if c == ">" and cmd[j:j + 1] in ("&", "|"):
                j += 1
            elif c == "&" and cmd[j:j + 1] == ">":
                j += 1
                j += cmd[j:j + 1] == ">"
            out.append(("op", cmd[i:j]))
            i = j - 1
        elif c == "#" and not buf and not open_word:
            while i < n and cmd[i] != "\n":
                i += 1
            continue
        else:
            buf.append(c)
        i += 1
    flush()
    return out


def segments(cmd: str, powershell: bool = False) -> list:
    """The single commands of a command line: [{"words": [...], "writes": [targets of > and >>]}, ...]."""
    out, cur, i = [], {"words": [], "writes": []}, 0
    toks = words(cmd, powershell)
    while i < len(toks):
        kind, text = toks[i]
        if kind == "op" and ">" in text and "<" not in text:
            if i + 1 < len(toks) and toks[i + 1][0] == "word" and not (text.endswith("&") and toks[i + 1][1].isdigit()):
                cur["writes"].append(toks[i + 1][1])
                i += 1
        elif kind == "op" and "<" in text:
            i += 1 if i + 1 < len(toks) and toks[i + 1][0] == "word" else 0
        elif kind == "op":
            if cur["words"] or cur["writes"]:
                out.append(cur)
            cur = {"words": [], "writes": []}
        elif kind == "word":
            cur["words"].append(text)
        i += 1
    if cur["words"] or cur["writes"]:
        out.append(cur)
    return out


_INLINE = re.compile(r"^(?:python[\d.]*|py|node|ruby|perl|php|deno|bun|osascript|uv)(?:\.exe)?$", re.I)
_CODE_WRITES = re.compile(r"write_text|write_bytes|writeFile|appendFile|WriteAll|AppendAll|\.write\(|\.dump\(|\.unlink\(|unlinkSync|rmSync|\.rename\("
                          r"|open\([^()]*,\s*(?:mode\s*=\s*)?[\"'][rbt]*[wax+]|\.open\(\s*(?:mode\s*=\s*)?[\"'][rbt]*[wax+]"
                          r"|os\.(?:remove|unlink|replace|rename|truncate)|shutil\.|\.truncate\(|print\([^()]*file\s*=", re.I)
_PATHLIKE = re.compile(r"[\"']([^\"'\n]*[/\\.][^\"'\n]*)[\"']")
_PS_WRITE_ALL = {"set-content", "sc", "add-content", "ac", "out-file", "clear-content", "clc", "new-item", "ni", "tee-object",
                 "export-csv", "epcsv", "export-clixml", "start-transcript"}
_PS_TAKE_ALL = {"remove-item", "ri", "del", "erase", "rd", "rmdir", "rename-item", "rni", "ren"}
_COPY = {"cp", "copy", "copy-item", "cpi", "xcopy", "robocopy", "rsync", "install", "ln", "ditto"}
_MOVE = {"mv", "move", "move-item", "mi"}


def _named(ws: list, *names):
    """The value after -Path, -Destination and so on; PowerShell accepts the beginning of a name too."""
    for flag, value in zip(ws, ws[1:]):
        if len(flag) > 2 and flag[0] == "-" and any(n.startswith(flag[1:].rstrip(":").lower()) for n in names):
            return value
    return None


def touched(cmd: str, powershell: bool = False) -> list:
    """The files a command line changes: [(how, path as written, folder it is meant from)]. how is write, copy, delete,
    edit (sed -i: not every word is a file) or code (a line of Python or the like that names the file and writes)."""
    plain, bodies = without_heredocs(cmd) if not powershell else (cmd, [])
    out, base = [], None
    parts = segments(plain, powershell)
    for seg in parts:
        ws = list(seg["words"])
        while ws and (re.fullmatch(r"[A-Za-z_]\w*=.*", ws[0]) or ws[0].lower() in ("sudo", "env", "command", "exec", "nohup", "time", "&", "then", "do", "else")):
            ws.pop(0)
        out += [("write", w, base) for w in seg["writes"]]
        if not ws:
            continue
        verb = re.split(r"[/\\]", ws[0])[-1].lower()
        verb = verb[:-4] if verb.endswith(".exe") else verb
        args = [w for w in ws[1:] if not re.match(r"-{1,2}[A-Za-z]", w)]
        if verb in ("cd", "set-location", "sl", "pushd", "push-location", "chdir"):
            if args:
                base = args[0] if base is None or re.match(r"[/~$%]|[A-Za-z]:", args[0]) else posixpath.join(base.replace("\\", "/"), args[0])
            continue
        if verb in ("tee", "touch", "truncate"):
            out += [("write", w, base) for w in args]
        elif verb in _PS_WRITE_ALL:
            named = _named(ws, "path", "literalpath", "filepath")
            out += [("write", w, base) for w in ([named] if named else args[:1])]
        elif verb in ("rm", "shred", "unlink") or verb in _PS_TAKE_ALL:
            out += [("delete", w, base) for w in args]
        elif verb in (_COPY | _MOVE) and len(args) >= 2:
            to = _named(ws, "destination") or args[-1]
            out.append(("copy", to, base))
            if verb in _MOVE:
                out += [("delete", w, base) for w in args if w != to]
        elif verb in ("sed", "gsed", "perl") and any(re.match(r"-[a-zA-Z]*i", w) for w in ws[1:]):
            out += [("edit", w, base) for w in args]
        elif verb == "dd":
            out += [("write", w[3:], base) for w in args if w.startswith("of=")]
        elif verb in ("curl", "wget"):
            for flag, value in zip(ws, ws[1:]):
                if flag in ("-o", "--output", "-O", "--output-document") and not (verb == "curl" and flag == "-O"):
                    out.append(("write", value, base))
        elif verb in ("iwr", "invoke-webrequest", "invoke-restmethod", "irm", "start-bitstransfer"):
            for flag, value in zip(ws, ws[1:]):
                if flag.lower() in ("-outfile", "-destination"):
                    out.append(("write", value, base))
        if _INLINE.match(verb):
            runs_file = next((w for w in ws[1:] if not w.startswith("-")), "") if not any(w in ("-c", "-e", "-") for w in ws[1:]) else ""
            code = "" if runs_file else "\n".join([*ws[1:], *bodies])
            if _CODE_WRITES.search(code):
                out += [("code", p, base) for p in _PATHLIKE.findall(code)]
    if powershell:
        for m in re.finditer(r"\[(?:System\.)?IO\.File\]::(?:Write|Append|Delete|Move|Copy|Create)\w*\(\s*[\"']([^\"']+)[\"']", cmd, re.I):
            out.append(("write", m.group(1), None))
    return out


# --- browser calls --------------------------------------------------------------------------------

def browser_steps(tool: str, inp: dict) -> list:
    """A call of any browser tool as plain steps: {"kind": navigate, click, type, key, script, upload or look, ...}. A batch
    gives one entry per action. "says" is what the call says about itself."""
    name = re.split(r"__", tool)[-1].lower().replace("-", "_")
    if name == "browser_batch":
        out = []
        for a in inp.get("actions") or []:
            if isinstance(a, dict):
                out += browser_steps(str(a.get("name") or ""), a.get("input") if isinstance(a.get("input"), dict) else {})
        return out
    step = {"kind": "look", "tab": str(inp.get("tabId") or ""), "says": " ".join(
        str(inp.get(k)) for k in ("action_summary", "element", "description") if isinstance(inp.get(k), str)).strip()}
    if name in ("navigate", "browser_navigate", "navigate_page", "new_page", "goto") or (name == "browser_tabs" and inp.get("url")):
        return [dict(step, kind="navigate", url=str(inp.get("url") or ""), new=bool(inp.get("newTab")) or name == "browser_tabs")]
    if name in ("browser_navigate_back", "tabs_select", "select_page") or (name == "browser_tabs" and inp.get("action") == "select"):
        return [dict(step, kind="switch")]
    if "upload" in name or name == "browser_drop":
        # upload_image sends a screenshot; "files" and "data" carry contents without saying which file they are
        paths = [p for k in ("paths", "path", "filePath", "file") for p in strings(inp.get(k))] if name != "upload_image" else []
        return [dict(step, kind="upload", paths=paths, nameless=not paths and bool(inp.get("files") or inp.get("data") or inp.get("imageId")))]
    if name == "computer":
        act = str(inp.get("action") or "").lower()
        if act == "type":
            return [dict(step, kind="type", texts=[str(inp.get("text") or "")])]
        if act == "key":
            return [dict(step, kind="key", key=str(inp.get("text") or ""))]
        return [dict(step, kind="click" if "click" in act or act == "left_click_drag" else "look")]
    if name in ("browser_click", "click", "browser_drag", "dblclick"):
        return [dict(step, kind="click")]
    if name in ("browser_type", "type_text", "fill", "form_input", "browser_fill_form", "fill_form", "browser_select_option"):
        fields = inp.get("fields") or inp.get("elements") or []
        texts = [str(inp[k]) for k in ("text", "value") if isinstance(inp.get(k), str)]
        texts += [str(f.get("value")) for f in fields if isinstance(f, dict) and isinstance(f.get("value"), str)]
        out = [dict(step, kind="type", texts=texts)]
        return out + ([dict(step, kind="key", key="Enter")] if inp.get("submit") else [])
    if name in ("browser_press_key", "press_key"):
        return [dict(step, kind="key", key=str(inp.get("key") or ""))]
    if name in ("javascript_tool", "browser_evaluate", "evaluate_script") or name.startswith("browser_run_code"):
        code = "\n".join(str(inp[k]) for k in ("text", "function", "code", "script") if isinstance(inp.get(k), str))
        if isinstance(inp.get("filename"), str) and name.startswith("browser_run_code"):
            code += "\n" + current_text(ROOT / clean_path(inp["filename"]))
        return [dict(step, kind="script", code=code)]
    return [step]


def browser_context() -> dict:
    ctx = read_json(BROWSER_CONTEXT, {})
    ctx["tabs"] = ctx["tabs"] if isinstance(ctx.get("tabs"), dict) else {}
    return ctx


def save_browser_context(ctx: dict) -> None:
    """The page each tab shows, so that a click can be judged by its page. Only addresses, without their parameters."""
    ctx["tabs"] = dict(list(ctx.get("tabs", {}).items())[-40:])
    tmp = BROWSER_CONTEXT.with_name(f".browser_context.{os.getpid()}.part")
    try:
        BROWSER_CONTEXT.parent.mkdir(parents=True, exist_ok=True)
        tmp.write_text(json.dumps(ctx), encoding="utf-8", newline="\n")
        os.replace(tmp, BROWSER_CONTEXT)
    except OSError:
        try:
            tmp.unlink()
        except OSError:
            pass


def address(url) -> str:
    """host and path of an address, small letters, without parameters."""
    s = str(url or "").strip()
    u = urlparse(s if re.match(r"[a-z][a-z0-9+.-]*:", s, re.I) else "https://" + s)
    return f"{(u.hostname or '')}{u.path}".casefold()


def page_of(step: dict, ctx: dict) -> str:
    """The address of the page a step works on, as far as it is known."""
    return str(ctx["tabs"].get(step["tab"]) or "") if step.get("tab") and step["tab"] in ctx["tabs"] else str(ctx.get("last") or "")


def follow(step: dict, ctx: dict) -> bool:
    """Take note of where a navigate step goes; True when the context changed."""
    if step["kind"] != "navigate" or not step.get("url") or step["url"].lower() in ("back", "forward", "reload"):
        return False
    where = address(step["url"])
    if step.get("tab") and not step.get("new"):
        ctx["tabs"][step["tab"]] = where
    ctx["last"] = where
    return True
