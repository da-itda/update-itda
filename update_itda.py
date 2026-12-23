#!/usr/bin/env python3
"""update-itda - update everything, then restart the AI sessions still running an old version.

  update-itda            packages -> Claude Code / Codex -> restart sessions
  update-itda --check    look only, change nothing
  update-itda restart    restart sessions only
  update-itda --yes      answer every question with its default
  update-itda lang ko    show messages in Korean from now on (back: lang en)

Sessions are restarted when they run inside herdr (https://herdr.dev).
Works on macOS (Homebrew) and Windows (winget). Needs only Python 3.9 or newer.
"""
import argparse
import glob
import json
import os
import re
import shlex
import shutil
import subprocess
import sys
import time
import unicodedata
from datetime import datetime
from pathlib import Path

WINDOWS = os.name == "nt"
KOREAN = False  # set in main()
STATE = Path.home() / ".update-itda"
AGENTS = ("claude", "codex")
READY = ("idle", "done")  # herdr states in which a session may be restarted

# Replacing these while they run can cut off the terminal, the remote connection or update-itda
# itself, so they are only reported.
HOLD_BREW = {"herdr", "ghostty", "iterm2", "wezterm", "kitty", "alacritty", "warp"}
HOLD_WINGET = ("herdr", "microsoft.powershell", "microsoft.windowsterminal", "python.",
               "tailscale.", "microsoft.openssh")
# Handled separately in step 2.
TOOL_PACKAGES = {"codex", "claude-code", "claude-code@latest", "openai.codex", "anthropic.claudecode"}

# Launch options kept on restart. Anything else (the prompt, --continue, --session-id, --print ...)
# changes what is run rather than how, so it is dropped.
KEEP = {
    "claude": {
        "switch": """--allow-dangerously-skip-permissions --dangerously-skip-permissions
            --allow-account-switch --ax-screen-reader --bare --brief --chrome --no-chrome
            --disable-slash-commands --exclude-dynamic-system-prompt-sections --ide
            --remote-control --restricted --safe-mode --strict-mcp-config --verbose""".split(),
        "one": """--agent --agents --append-system-prompt --append-system-prompt-file
            --autocompact --debug-file --effort --fallback-model --model -n --name
            --permission-mode --plugin-dir --plugin-url --remote-control-session-name-prefix
            --setting-sources --settings --system-prompt --system-prompt-file
            --system-prompt-snapshot""".split(),
        "many": """--add-dir --allowedTools --allowed-tools --betas --disallowedTools
            --disallowed-tools --mcp-config --tools""".split(),
    },
    "codex": {
        "switch": """--approve-for-me --dangerously-bypass-approvals-and-sandbox
            --dangerously-bypass-hook-trust --no-alt-screen --no-daemon --oss --search
            --strict-config --yolo""".split(),
        "one": """--add-dir -a --ask-for-approval -c --config -C --cd --disable --enable
            --local-provider -m --model -p --profile --remote --remote-auth-token-env
            -s --sandbox""".split(),
        "many": [],
    },
}


# ---------------------------------------------------------------- language

DRAFT = "unsent text in the input box"
BACKGROUND = "background task running"
NO_MODE = "permission mode not certain"

KO = {
    __doc__: """update-itda - 업데이트하고, 예전 버전으로 실행 중인 AI 세션을 다시 켭니다.

  update-itda            패키지 -> Claude Code / Codex -> 세션 재시작
  update-itda --check    확인만 (아무것도 바꾸지 않음)
  update-itda restart    세션 재시작만
  update-itda --yes      모든 질문에 기본값으로 답함
  update-itda lang ko    앞으로 한국어로 표시 (영어로: lang en)

세션 재시작은 herdr(https://herdr.dev) 안에서 실행 중인 세션이 대상입니다.
macOS(Homebrew)와 Windows(winget)에서 동작하며 Python 3.9 이상만 있으면 됩니다.
""",
    "herdr error": "herdr 오류",
    "brew update failed: continuing with what is known": "brew update 실패: 지금 있는 정보로 계속합니다",
    "could not read the result of brew outdated": "brew outdated 결과를 읽지 못했습니다",
    "package check": "패키지 확인",
    "no Homebrew or winget, skipped": "Homebrew나 winget이 없어 건너뜀",
    "{name}  new version available (update it yourself)": "{name}  새 버전 있음 (직접 업데이트하세요)",
    "no packages to upgrade": "업그레이드할 패키지 없음",
    "Upgrade all {n}? [{hint}, or numbers like 1 3 5-7]":
        "{n}개를 모두 업그레이드할까요? [{hint}, 또는 번호 1 3 5-7]",
    "package upgrade skipped": "패키지 업그레이드를 건너뜀",
    "{n} upgraded": "{n}개 완료",
    ", failed: {names}": ", 실패: {names}",
    "{kind}: not installed": "{kind}: 설치되어 있지 않음",
    "{kind} installed version {v}": "{kind} 설치된 버전 {v}",
    "unknown": "알 수 없음",
    "{kind}: update failed (now {v})": "{kind}: 업데이트 실패 (현재 {v})",
    "{kind} update": "{kind} 업데이트",
    "{kind}  {v} (no change)": "{kind}  {v} (변경 없음)",
    "installed version unknown": "설치된 버전을 알 수 없음",
    "running {run} is newer than the installed {inst}": "실행 중인 {run}이 설치본 {inst}보다 새 버전",
    "runs from another install location": "다른 위치에 설치된 실행 파일",
    "start time unknown": "시작 시각을 알 수 없음",
    "earlier → {v}": "이전 버전 → {v}",
    "process not found": "프로세스를 찾지 못함",
    "conversation ID not certain": "대화 ID를 확인하지 못함",
    "working": "작업 중",
    "status: {v}": "상태: {v}",
    "started without a shell (exiting closes the pane)": "셸 없이 실행됨 (끄면 pane이 닫힘)",
    "started with {name} set": "환경 변수로 실행됨 ({name})",
    "background task running": "백그라운드 작업 있음",
    "unsent text in the input box": "입력창에 써 둔 글 있음",
    "permission mode not certain": "권한 모드를 확인하지 못함",
    "same conversation open in several panes": "같은 대화가 여러 pane에 있음",
    "skipped: its state just changed": "그 사이 상태가 바뀌어 건너뜀",
    "skipped: its conversation just changed": "그 사이 대화가 바뀌어 건너뜀",
    "skipped: text was just typed into it": "그 사이 입력창에 글이 생겨 건너뜀",
    "{pane} restarting. Recovery command: {cmd}": "{pane} 재시작 시작. 복구 명령: {cmd}",
    "did not exit, left as it is": "종료되지 않아 그대로 둠",
    "the shell did not come back. Run it yourself: {cmd}": "셸로 돌아오지 않았습니다. 직접 실행: {cmd}",
    "did not start again. Run it yourself: {cmd}": "다시 켜지지 않았습니다. 직접 실행: {cmd}",
    "{pane} restarted (pid {old} -> {new})": "{pane} 재시작 완료 (pid {old} -> {new})",
    "{v}  (could not restore the agent name '{name}')": "{v}  (에이전트 이름 '{name}'을 되돌리지 못했습니다)",
    "{v}  (restarted, but it is asking a question: please answer it)":
        "{v}  (다시 켰지만 질문 창이 떠 있습니다. 직접 답해 주세요)",
    "{v}  (permission mode differs, it was: {mode})": "{v}  (권한 모드가 전과 다릅니다. 이전: {mode})",
    "herdr is not installed, skipped": "herdr가 없어 건너뜀",
    "could not connect to herdr: {e}": "herdr에 연결하지 못했습니다: {e}",
    "session check": "세션 확인",
    "{name}: {v} (left alone)": "{name}: {v} (건드리지 않음)",
    "{n} up to date, {old} on an old version": "최신 버전 {n}개, 예전 버전 {old}개",
    ", {n} unknown": ", 판단 불가 {n}개",
    "herdr's {kind} integration is outdated. To update: herdr integration install {kind}":
        "herdr의 {kind} 연동이 예전 버전입니다. 업데이트: herdr integration install {kind}",
    "Enter: restart   numbers (1 3 5-7): select/deselect   q: cancel >":
        "Enter: 재시작   번호(1 3 5-7): 선택/해제   q: 취소 >",
    "session restart skipped": "세션 재시작을 건너뜀",
    "Note: the unsent text in {pane} will be lost": "주의: {pane}에 써 둔 글은 사라집니다",
    "{pane} cannot be selected: {note}": "{pane}은(는) 선택할 수 없습니다: {note}",
    "not selected": "선택 안 함",
    "{pane} failed: {detail}": "{pane} 실패: {detail}",
    "The remaining {n} are not restarted, so the problem is not repeated":
        "같은 문제가 반복되지 않도록 남은 {n}개는 재시작하지 않습니다",
    "commands": "명령",
    "options": "옵션",
    "restart sessions only (without it: also update packages and Claude/Codex)":
        "세션 재시작만 (생략하면 패키지와 Claude/Codex 업데이트까지 모두)",
    "show this help": "이 도움말 보기",
    "look only, change nothing": "확인만 하고 아무것도 바꾸지 않음",
    "answer every question with its default": "모든 질문에 기본값으로 답함",
    "only this pane (can be repeated)": "이 pane만 대상으로 함 (여러 번 가능)",
    "also restart sessions that are up to date": "최신 버전 세션도 재시작 대상에 포함",
    "AI sessions (herdr)": "AI 세션 (herdr)",
    "Packages ({name})": "패키지 ({name})",
    " - check only": " - 확인만",
    "Stopped. If a session was being restarted, its recovery command is here:":
        "중단했습니다. 재시작 중이던 세션이 있으면 복구 명령은 여기에 있습니다:",
    "Checked only. Nothing was changed.": "확인만 했습니다. 바뀐 것은 없습니다.",
    "Done": "완료",
    "{up} upgraded · {again} restarted · {skipped} skipped · {failed} failed":
        "업그레이드 {up} · 재시작 {again} · 건너뜀 {skipped} · 실패 {failed}",
    "Please check: ": "직접 확인해 주세요: ",
    "Failed: ": "실패: ",
    "Failed items: ": "실패한 항목: ",
    "update-itda [restart | lang en|ko] [options]": "update-itda [restart | lang en|ko] [옵션]",
    "set the language: en or ko (remembered)": "언어 설정: en 또는 ko (저장됨)",
    "language for this run only: en or ko": "이번 실행에만 쓸 언어: en 또는 ko",
    "Language: {name}": "언어: {name}",
    "Change it with: update-itda lang en  or  update-itda lang ko":
        "바꾸려면: update-itda lang en  또는  update-itda lang ko",
    "Unknown language: {v}. Use en or ko.": "모르는 언어입니다: {v}. en 또는 ko를 쓰세요.",
    "Language set to {name}.": "언어를 바꿨습니다: {name}",
    "UPDATE_ITDA_LANG is set and still wins over this setting.":
        "UPDATE_ITDA_LANG이 설정되어 있어 그 값이 이 설정보다 먼저 적용됩니다.",
    "{name}: only after lang": "{name}: lang 뒤에만 쓸 수 있습니다",
}


LANGUAGES = {"en": "English", "ko": "한국어"}
SETTINGS = STATE / "settings.json"


def saved_language():
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            return json.load(f).get("lang")
    except (OSError, ValueError, AttributeError):
        return None


def language(option=None):
    """English unless the user chose otherwise: --lang, then UPDATE_ITDA_LANG, then `update-itda lang`."""
    for chosen in (option, os.environ.get("UPDATE_ITDA_LANG"), saved_language()):
        if chosen and chosen.lower()[:2] in LANGUAGES:
            return chosen.lower()[:2]
    return "en"


def save_language(code):
    STATE.mkdir(mode=0o700, exist_ok=True)
    try:
        with open(SETTINGS, encoding="utf-8") as f:
            settings = json.load(f)
    except (OSError, ValueError):
        settings = {}
    settings = settings if isinstance(settings, dict) else {}
    settings["lang"] = code
    SETTINGS.write_text(json.dumps(settings, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")


def step_language(value):
    global KOREAN
    if not value:
        print(tr("Language: {name}", name=LANGUAGES[language()]))
        print(tr("Change it with: update-itda lang en  or  update-itda lang ko"))
        return 0
    code = value.lower()[:2]
    if code not in LANGUAGES:
        print(tr("Unknown language: {v}. Use en or ko.", v=value))
        return 2
    save_language(code)
    KOREAN = code == "ko"
    print(tr("Language set to {name}.", name=LANGUAGES[code]))
    if os.environ.get("UPDATE_ITDA_LANG"):
        print(tr("UPDATE_ITDA_LANG is set and still wins over this setting."))
    return 0


def tr(text, **values):
    return (KO[text] if KOREAN else text).format(**values)


# ---------------------------------------------------------------- output

def color(code, text):
    if not sys.stdout.isatty() or os.environ.get("NO_COLOR"):
        return text
    return f"\033[{code}m{text}\033[0m"


def ok(text):
    print(f"  {color('32', '✓')} {text}", flush=True)


def skip(text):
    print(f"  {color('2', '-')} {text}", flush=True)


def bad(text):
    print(f"  {color('31', '✗')} {text}", flush=True)


def title(step, total, text):
    print("\n" + color("1", f"[{step}/{total}] {text}"), flush=True)


def pad(text, width):
    """Cut and fill to a width, counting characters such as Hangul as two columns."""
    out, used = "", 0
    for ch in text:
        w = 2 if unicodedata.east_asian_width(ch) in "WF" else 1
        if used + w > width:
            break
        out, used = out + ch, used + w
    return out + " " * (width - used)


def ask(question, default):
    try:
        return input(f"  {question} ").strip().lower() or default
    except EOFError:
        print()
        return "n"


# ---------------------------------------------------------------- running commands

def capture(cmd, timeout=60, env=None):
    """(exit code, output), or (None, reason) if it cannot run."""
    try:
        p = subprocess.run(cmd, capture_output=True, timeout=timeout, stdin=subprocess.DEVNULL,
                           env={**os.environ, **(env or {})})
    except (OSError, subprocess.TimeoutExpired) as e:
        return None, str(e)
    text = p.stdout.decode("utf-8", "replace")
    return p.returncode, text or p.stderr.decode("utf-8", "replace")


def stream(cmd):
    """Run with live output (a password can be typed)."""
    print(color("2", "  $ " + " ".join(cmd)), flush=True)
    try:
        return subprocess.run(cmd).returncode & 0xFFFFFFFF in (0, NO_UPGRADE)
    except OSError as e:
        bad(str(e))
        return False


def version_of(text):
    m = re.search(r"\d+\.\d+\.\d+", text or "")
    return m.group(0) if m else None


def vkey(version):
    return tuple(int(n) for n in version.split("."))


def installed(kind):
    """(path of the executable, version)"""
    path = shutil.which(kind)
    if not path:
        return None, None
    code, out = capture([path, "--version"])
    return path, version_of(out) if code == 0 else None


# ---------------------------------------------------------------- 1. packages

def brew_outdated(update):
    if update and not stream(["brew", "update"]):
        bad(tr("brew update failed: continuing with what is known"))
    code, out = capture(["brew", "outdated", "--json=v2"], 180, {"HOMEBREW_NO_AUTO_UPDATE": "1"})
    if code is None or not out.lstrip().startswith("{"):
        raise RuntimeError(tr("could not read the result of brew outdated"))
    data, items = json.loads(out), []
    for group in ("formulae", "casks"):
        for p in data.get(group, []):
            if not p.get("pinned"):
                items.append({"id": p["name"], "kind": group, "new": p["current_version"],
                              "old": ", ".join(p["installed_versions"]),
                              "hold": p["name"] in HOLD_BREW})
    return items


def parse_winget(text):
    """Read the winget table from the right: names contain spaces and headers are localized."""
    items = []
    for line in text.splitlines():
        m = re.match(r"^(.*?)\s+(\S+)\s+((?:< )?\S+)\s+(\S+)\s+(?:winget|msstore)\s*$", line)
        if m and "…" not in m.group(2):
            pid = m.group(2)
            items.append({"id": pid, "kind": "winget", "old": m.group(3), "new": m.group(4),
                          "hold": pid.lower().startswith(HOLD_WINGET)})
    return items


def packages_outdated(update):
    if WINDOWS:
        if not shutil.which("winget"):
            return None
        code, out = capture(["winget", "upgrade", "--disable-interactivity",
                             "--accept-source-agreements"], 180)
        if code is None:
            raise RuntimeError(out)
        items = parse_winget(out)
    elif shutil.which("brew"):
        items = brew_outdated(update)
    else:
        return None
    return [i for i in items if i["id"].lower() not in TOOL_PACKAGES]


def upgrade_packages(items):
    if WINDOWS:
        return [i["id"] for i in items if not stream(
            ["winget", "upgrade", "--id", i["id"], "--exact", "--silent", "--disable-interactivity",
             "--accept-source-agreements", "--accept-package-agreements"])]
    for group, flag in (("formulae", "--formula"), ("casks", "--cask")):
        names = [i["id"] for i in items if i["kind"] == group]
        if names:
            stream(["brew", "upgrade", flag, *names])
    left = {i["id"] for i in brew_outdated(False)}
    return [i["id"] for i in items if i["id"] in left]


def step_packages(args, summary):
    try:
        items = packages_outdated(update=not args.check)
    except (RuntimeError, ValueError) as e:
        bad(str(e))
        summary["failed"].append(tr("package check"))
        return
    if items is None:
        return skip(tr("no Homebrew or winget, skipped"))
    todo = [i for i in items if not i["hold"]]
    held = [i for i in items if i["hold"]]
    for n, i in enumerate(todo, 1):
        print(f"  {n:3} {pad(i['id'], 42)} {i['old']} → {i['new']}")
    for i in held:
        skip(tr("{name}  new version available (update it yourself)", name=f"{i['id']} {i['old']} → {i['new']}"))
    if not todo:
        return ok(tr("no packages to upgrade"))
    if args.check:
        return
    default = "n" if WINDOWS else "y"
    hint = "y/N" if WINDOWS else "Y/n"
    answer = default if args.yes else ask(
        tr("Upgrade all {n}? [{hint}, or numbers like 1 3 5-7]", n=len(todo), hint=hint), default)
    if answer == "y":
        chosen = todo
    else:
        chosen = [todo[n - 1] for n in sorted(parse_numbers(answer, len(todo)) or [])]
    if not chosen:
        return skip(tr("package upgrade skipped"))
    failed = upgrade_packages(chosen)
    summary["upgraded"] += len(chosen) - len(failed)
    summary["failed"] += failed
    (bad if failed else ok)(tr("{n} upgraded", n=len(chosen) - len(failed)) +
                            (tr(", failed: {names}", names=", ".join(failed)) if failed else ""))


def parse_numbers(text, count):
    """'1 3 5-7' -> {1,3,5,6,7}, None if it is not a list of numbers"""
    out = set()
    for part in text.replace(",", " ").split():
        m = re.fullmatch(r"(\d+)(?:-(\d+))?", part)
        if not m:
            return None
        lo, hi = int(m.group(1)), int(m.group(2) or m.group(1))
        if not 1 <= lo <= hi <= count:
            return None
        out.update(range(lo, hi + 1))
    return out


# ---------------------------------------------------------------- 2. Claude / Codex

WINGET_ID = {"claude": "Anthropic.ClaudeCode", "codex": "OpenAI.Codex"}
NO_UPGRADE = 0x8A15002B  # winget: already the latest version


def tool_command(kind, path):
    """Update with whatever installed it: Homebrew, winget, or the tool's own updater."""
    real = os.path.realpath(path)
    cask = re.search(r"/Caskroom/([^/]+)/", real)
    if cask:
        return ["brew", "upgrade", "--cask", cask.group(1)]
    if re.search(r"[\\/]WinGet[\\/]", path + real, re.I):
        return ["winget", "upgrade", "--id", WINGET_ID[kind], "--exact", "--disable-interactivity",
                "--accept-source-agreements", "--accept-package-agreements"]
    return [path if WINDOWS else kind, "update"]


def step_tools(args, summary):
    for kind in AGENTS:
        path, before = installed(kind)
        if not path:
            skip(tr("{kind}: not installed", kind=kind))
            continue
        if args.check:
            ok(tr("{kind} installed version {v}", kind=pad(kind, 7), v=before or tr("unknown")))
            continue
        success = stream(tool_command(kind, path))
        _, after = installed(kind)
        if not success or not after:
            bad(tr("{kind}: update failed (now {v})", kind=kind, v=after or tr("unknown")))
            summary["failed"].append(tr("{kind} update", kind=kind))
        elif after != before:
            ok(f"{kind}  {before} → {after}")
            summary["upgraded"] += 1
        else:
            ok(tr("{kind}  {v} (no change)", kind=kind, v=after))


# ---------------------------------------------------------------- 3. sessions

def herdr(*args, check=True):
    code, out = capture(["herdr", *args], 20)
    try:
        data = json.loads(out) if out.strip() else {}
    except ValueError:
        data = {}
    if check and (code != 0 or "error" in data):
        raise RuntimeError((data.get("error") or {}).get("message") or out.strip()[:200] or tr("herdr error"))
    return data.get("result") or {}


def base(path):
    name = re.split(r"[\\/]", str(path))[-1].lower().lstrip("-")
    return name[:-4] if name.endswith(".exe") else name


def foreground(pane):
    info = herdr("pane", "process-info", "--pane", pane).get("process_info") or {}
    return info.get("foreground_processes") or [], info.get("shell_pid")


def agent_process(procs, kind):
    """(pid, argv) of the agent running in a pane, or (None, None)."""
    for p in procs:
        argv = p.get("argv") or []
        for i, token in enumerate(argv[:2]):  # also `node /path/codex ...`
            if base(token) == kind and "--print" not in argv and not (kind == "claude" and "-p" in argv):
                return p["pid"], argv[i:]
    return None, None


SHELLS = {"zsh", "bash", "sh", "dash", "ksh", "fish", "pwsh", "powershell", "cmd", "nu"}


def process_table():
    """pid -> {ppid, start, name, cmd}"""
    table = {}
    if WINDOWS:
        script = ("[Console]::OutputEncoding=[Text.UTF8Encoding]::new();"
                  "Get-CimInstance Win32_Process | ForEach-Object { '{0}|{1}|{2}|{3}|{4}' -f $_.ProcessId,"
                  "$_.ParentProcessId,$(if($_.CreationDate){([DateTimeOffset]$_.CreationDate)"
                  ".ToUnixTimeSeconds()}else{0}),$_.Name,($_.CommandLine -replace '\\s+',' ') }")
        _, out = capture(["powershell", "-NoProfile", "-NonInteractive", "-Command", script], 60)
        for line in out.splitlines():
            f = line.strip().split("|", 4)
            if len(f) == 5 and f[0].isdigit():
                table[int(f[0])] = {"ppid": int(f[1]), "start": float(f[2]), "name": f[3], "cmd": f[4]}
        return table
    _, out = capture(["ps", "-axwwo", "pid=,ppid=,lstart=,command="], env={"LC_ALL": "C"})
    for line in out.splitlines():
        f = line.split(None, 7)
        if len(f) == 8:
            try:
                start = datetime.strptime(" ".join(f[2:7]), "%a %b %d %H:%M:%S %Y").timestamp()
                table[int(f[0])] = {"ppid": int(f[1]), "start": start, "cmd": f[7],
                                     "name": f[7].split(" ", 1)[0]}
            except ValueError:
                continue
    return table


def alive(pid):
    if WINDOWS:
        import ctypes
        k = ctypes.windll.kernel32
        k.OpenProcess.restype = ctypes.c_void_p
        handle = k.OpenProcess(0x1000, False, pid)  # QUERY_LIMITED_INFORMATION
        if not handle:
            return False
        code = ctypes.c_ulong()
        k.GetExitCodeProcess(ctypes.c_void_p(handle), ctypes.byref(code))
        k.CloseHandle(ctypes.c_void_p(handle))
        return code.value == 259  # STILL_ACTIVE
    try:
        os.kill(pid, 0)
        return True
    except ProcessLookupError:
        return False
    except PermissionError:
        return True


def running_version(pid):
    """The version in the path of the running executable, or None."""
    if WINDOWS:
        return None
    _, out = capture(["lsof", "-a", "-p", str(pid), "-d", "txt", "-Fn"])
    m = re.search(r"(?:versions/(?:bundles/)?|Caskroom/[^/\n]+/|releases/)(\d+\.\d+\.\d+)", out)
    return m.group(1) if m else None


def file_time(path):
    st = os.stat(os.path.realpath(path))
    return max(st.st_mtime, st.st_ctime)


def judge(run_v, inst_v, argv0, inst_path, start):
    """('old'|'current'|'unknown', text)"""
    if not inst_path or not inst_v:
        return "unknown", tr("installed version unknown")
    if run_v:
        if vkey(run_v) < vkey(inst_v):
            return "old", f"{run_v} → {inst_v}"
        if vkey(run_v) > vkey(inst_v):
            return "unknown", tr("running {run} is newer than the installed {inst}", run=run_v, inst=inst_v)
        return "current", run_v
    # Version unknown: it is old if the same executable was replaced after the session started.
    if os.path.isabs(argv0) and os.path.normcase(argv0) != os.path.normcase(inst_path):
        return "unknown", tr("runs from another install location")
    if not start:
        return "unknown", tr("start time unknown")
    if file_time(inst_path) > start:
        return "old", tr("earlier → {v}", v=inst_v)
    return "current", inst_v


def typed_text(ansi):
    """Text the user typed but did not send. Dim text (suggestions, hints) does not count."""
    result = ""
    for line in ansi.splitlines():
        dim, visible, pos = False, [], 0
        for m in re.finditer(r"\x1b\[([0-9;:]*)([A-Za-z])|\x1b\][^\x07\x1b]*(?:\x07|\x1b\\)", line):
            visible += [(c, dim) for c in line[pos:m.start()]]
            pos = m.end()
            if m.group(2) == "m":
                codes = (m.group(1) or "0").split(";")
                i = 0
                while i < len(codes):
                    if codes[i] in ("38", "48"):  # color values are not attributes
                        i += 5 if codes[i + 1:i + 2] == ["2"] else 3
                        continue
                    if codes[i] == "2":
                        dim = True
                    elif codes[i] in ("", "0", "22"):
                        dim = False
                    i += 1
        visible += [(c, dim) for c in line[pos:]]
        text = "".join(c for c, _ in visible)
        m = re.match(r"\s*[❯›>](?:\s|$)", text)
        if m:  # the last prompt line is the input box
            result = "".join(c for c, d in visible[m.end():] if not d).replace("█", "").strip()
    return result


def option_groups(kind, argv):
    """Only the options to keep, without duplicates: [[name, value], ...]"""
    spec, groups, args, i = KEEP[kind], [], [str(a) for a in argv[1:]], 0
    while i < len(args):
        token = args[i]
        i += 1
        if token == "--":
            break
        name = token.split("=", 1)[0]
        if token in spec["switch"]:
            groups.append([token])
        elif token in spec["one"]:
            if i < len(args):
                groups.append([token, args[i]])
                i += 1
        elif token in spec["many"]:
            while i < len(args) and not args[i].startswith("-"):
                groups.append([token, args[i]])
                i += 1
        elif "=" in token and name.startswith("--") and name in spec["one"] + spec["many"]:
            groups.append([token])
        elif not token.startswith("--") and token[:2] in spec["one"]:
            groups.append([token])
    unique = []
    for g in groups:
        if g not in unique:
            unique.append(g)
    return unique


def option_value(groups, *names):
    """The last value given, as `--name value` or `--name=value`."""
    value = None
    for g in groups:
        name, _, attached = g[0].partition("=")
        if name in names:
            value = g[1] if len(g) > 1 else attached
    return value


def without(groups, *names):
    return [g for g in groups if g[0].split("=", 1)[0] not in names]


def current_options(kind, argv, now):
    """Adjust the launch options to the current state (now).

    Without options, Claude and Codex restore the last permissions and model themselves. Options
    that no longer match are replaced or dropped, so that a launch option can never override what
    was changed since and widen the permissions.
    """
    groups = option_groups(kind, argv)
    if kind == "claude":
        skip_flag, allow = "--dangerously-skip-permissions", "--allow-dangerously-skip-permissions"
        if now.get("mode"):
            could_bypass = (any(g[0] in (skip_flag, allow) for g in groups)
                            or option_value(groups, "--permission-mode") == "bypassPermissions")
            groups = without(groups, skip_flag, allow, "--permission-mode")
            groups += [[allow]] if could_bypass else []
            groups.append(["--permission-mode", now["mode"]])
        launched = re.sub(r"\[.*", "", option_value(groups, "--model") or "")
        if launched and now.get("model") and launched not in now["model"]:
            groups = without(groups, "--model")
        return groups
    yolo = ("--yolo", "--dangerously-bypass-approvals-and-sandbox")
    all_open = any(g[0] in yolo for g in groups)
    approval = "never" if all_open else option_value(groups, "-a", "--ask-for-approval")
    sandbox = "danger-full-access" if all_open else option_value(groups, "-s", "--sandbox")
    if any(want and have and want != have for want, have in
           ((approval, now.get("approval")), (sandbox, now.get("sandbox")))):
        groups = without(groups, *yolo, "-a", "--ask-for-approval", "-s", "--sandbox", "--approve-for-me")
        groups = [g for g in groups if not re.match(r"(approval_policy|sandbox_mode)=", g[-1])]
    model = option_value(groups, "-m", "--model")
    if model and now.get("model") and model != now["model"]:
        groups = without(groups, "-m", "--model")
    # Otherwise an "Update now" dialog can come up and block the conversation.
    if not any(g[-1].startswith("check_for_update_on_startup=") for g in groups):
        groups.append(["-c", "check_for_update_on_startup=false"])
    return groups


def conversation_id(agent, argv):
    """The conversation ID herdr knows, or the one in the command line of a session not used since."""
    value = (agent.get("agent_session") or {}).get("value")
    if not value and argv:
        m = re.search(r" (?:--resume|resume)[ =]([0-9a-f]{8}-[0-9a-f-]{27})(?: |$)", " ".join(argv))
        value = m and m.group(1)
    return value


MODES = {"bypass permissions": "bypassPermissions", "auto mode": "auto", "manual mode": "manual",
         "accept edits": "acceptEdits", "plan mode": "plan"}


def status_line(ansi):
    """Claude's status line, found by its symbol so the same words in the conversation do not match."""
    text = re.sub(r"\x1b\[[0-9;:]*[A-Za-z]", "", ansi)
    lines = [l.strip() for l in text.splitlines() if re.match(r"\s*[⏵⏸]+\s+[a-z ]+ on\b", l)]
    return lines[-1] if lines else ""


def transcript(kind, session_id):
    """The transcript file, or None."""
    if kind == "claude":
        pattern = os.path.join(os.environ.get("CLAUDE_CONFIG_DIR") or Path.home() / ".claude",
                               "projects", "*", session_id + ".jsonl")
    else:
        pattern = os.path.join(os.environ.get("CODEX_HOME") or Path.home() / ".codex",
                               "sessions", "**", f"*{session_id}.jsonl")
    return next(iter(glob.glob(pattern, recursive=True)), None)


def wrong_folder(kind, session_id, cwd):
    """Was this Codex conversation started in another folder (the ID of another pane)?"""
    path = transcript(kind, session_id) if kind == "codex" else None
    if not path or not cwd:
        return False
    try:
        with open(path, encoding="utf-8", errors="replace") as f:
            started = (json.loads(f.readline()).get("payload") or {}).get("cwd")
    except (OSError, ValueError):
        return False
    return bool(started) and os.path.normcase(os.path.realpath(started)) != os.path.normcase(os.path.realpath(cwd))


def session_id(kind, agent, argv):
    """The conversation to reopen, or None if it is not certain.

    Codex panes can share one background server, and herdr then records the ID of another pane.
    So a Codex conversation is accepted only if it is the single one whose name matches the
    terminal title and whose folder matches the pane.
    """
    if kind != "codex":
        return conversation_id(agent, argv)
    names = {}
    try:
        with open(Path(os.environ.get("CODEX_HOME") or Path.home() / ".codex") / "session_index.jsonl",
                  encoding="utf-8", errors="replace") as f:
            for line in f:
                try:
                    d = json.loads(line)
                    names[d["id"]] = d["thread_name"]  # renaming appends a new line
                except (ValueError, KeyError, TypeError):
                    continue
    except OSError:
        return None
    title = (agent.get("terminal_title_stripped") or "").rsplit(" | ", 1)[0].strip()
    same = [i for i, name in names.items() if title and name and name.strip() == title
            and transcript(kind, i) and not wrong_folder(kind, i, agent.get("cwd"))]
    launched = conversation_id({}, argv)
    return launched if launched in same else same[0] if len(same) == 1 else None


def session_state(kind, session_id, ansi):
    """Current permission mode and model: from the screen first, else the last value in the transcript."""
    now, path = {}, transcript(kind, session_id)
    if path:
        with open(path, "rb") as f:
            f.seek(max(0, os.path.getsize(path) - 8_000_000))  # only the end of a long transcript
            for line in f:
                if not any(k in line for k in (b'"permissionMode"', b'"assistant"', b'"turn_context"')):
                    continue
                try:
                    d = json.loads(line)
                except ValueError:
                    continue
                if d.get("isSidechain"):
                    continue
                if kind == "codex" and d.get("type") == "turn_context":
                    c = d.get("payload") or {}
                    box = c.get("sandbox_policy")
                    now = {"approval": c.get("approval_policy"), "model": c.get("model"),
                           "sandbox": box.get("type") if isinstance(box, dict) else box}
                elif kind == "claude":
                    now["mode"] = d.get("permissionMode") or now.get("mode")
                    model = (d.get("message") or {}).get("model") if d.get("type") == "assistant" else None
                    if model and not model.startswith("<"):
                        now["model"] = model
    if kind == "claude":
        m = re.match(r"[⏵⏸]+\s+([a-z ]+) on\b", status_line(ansi))
        if m and m.group(1) in MODES:
            now["mode"] = MODES[m.group(1)]
        if now.get("mode") == "default":  # "default" in transcripts, "manual" as an option
            now["mode"] = "manual"
    return now


def resume_argv(kind, session_id, argv, inst_path, now):
    exe = inst_path if WINDOWS and inst_path.lower().endswith(".exe") else kind
    verb = "--resume" if kind == "claude" else "resume"
    return [exe, verb, session_id, *[t for g in current_options(kind, argv, now) for t in g]]


def closes_with_agent(pid, shell_pid, table):
    """Does the pane close when the agent exits (started without a shell, or by a one-command shell)?"""
    shell = table.get(shell_pid) or {}
    if pid == shell_pid or base(shell.get("name", "")) not in SHELLS:
        return True
    cmd = shell.get("cmd", "")
    if WINDOWS:
        return bool(re.search(r"\s[/-]c(ommand)?\s", cmd, re.I) and not re.search(r"\s-noexit\s", cmd, re.I))
    return bool(re.search(r"\s-[a-z]*c(\s|$)", cmd))


def special_env(pid):
    """Name of an account or server variable set only for this session. The value is never used."""
    if WINDOWS:
        return None
    _, out = capture(["ps", "eww", "-o", "command=", "-p", str(pid)])
    names = re.findall(r"\s(CLAUDE_CONFIG_DIR|CODEX_HOME|ANTHROPIC_[A-Z_]+|OPENAI_[A-Z_]+|CLAUDE_CODE_USE_[A-Z]+)=", out)
    return next((n for n in names if n not in os.environ), None)


def command_line(argv, shell):
    if shell in ("pwsh", "powershell"):
        return "& " + " ".join("'" + a.replace("'", "''") + "'" for a in argv)
    if shell == "cmd":
        return subprocess.list2cmdline(argv)
    return shlex.join(argv)


def find_sessions(panes, force):
    table, versions, sessions = process_table(), {k: installed(k) for k in AGENTS}, []
    for a in herdr("agent", "list").get("agents") or []:
        kind, pane = a.get("agent"), a["pane_id"]
        if kind not in AGENTS or (panes and pane not in panes):
            continue
        path, inst_v = versions[kind]
        s = {"pane": pane, "kind": kind, "status": a.get("agent_status"), "path": path, "installed": inst_v,
             "id": None, "note": "", "pick": False, "name": a.get("name"),
             "label": a.get("terminal_title_stripped") or os.path.basename(a.get("cwd") or "")}
        sessions.append(s)
        try:
            procs, shell_pid = foreground(pane)
            s["pid"], s["argv"] = agent_process(procs, kind)
            s["id"] = session_id(kind, a, s["argv"])
        except RuntimeError as e:
            s["pid"], s["argv"] = None, None
            s["note"] = str(e)
        if not s["pid"]:
            s["state"], s["version"] = "unknown", s["note"] or tr("process not found")
            continue
        info = table.get(s["pid"], {})
        s["state"], s["version"] = judge(running_version(s["pid"]), inst_v, s["argv"][0], path, info.get("start"))
        if force and s["state"] == "current":
            s["state"] = "old"
        if s["state"] != "old":
            continue
        if not re.fullmatch(r"[\w.:-]+", s["id"] or ""):
            s["note"] = tr("conversation ID not certain")
        elif s["status"] not in READY:
            s["note"] = tr("working") if s["status"] == "working" else tr("status: {v}", v=s["status"])
        elif closes_with_agent(s["pid"], shell_pid, table):
            s["note"] = tr("started without a shell (exiting closes the pane)")
        elif special_env(s["pid"]):
            s["note"] = tr("started with {name} set", name=special_env(s["pid"]))
        else:
            screen = read_screen(pane)
            if (any(p["ppid"] == s["pid"] and "shell-snapshots" in p["cmd"] for p in table.values())
                    or re.search(r"· \d+ (shell|monitor|agent|task)s?\b", status_line(screen))):
                s["note"] = tr(BACKGROUND)
            elif typed_text(screen):
                s["note"] = tr(DRAFT)
            elif not session_state(kind, s["id"], screen).get("mode" if kind == "claude" else "approval"):
                s["note"] = tr(NO_MODE)
            else:
                s["pick"] = True
    for s in sessions:
        if s["id"] and sum(x["id"] == s["id"] for x in sessions) > 1:
            s["pick"], s["note"] = False, tr("same conversation open in several panes")
    return sessions


def read_screen(pane):
    code, out = capture(["herdr", "pane", "read", pane, "--source", "visible", "--format", "ansi"], 20)
    return out if code == 0 else ""


def wait(test, seconds, every=0.3):
    end = time.time() + seconds
    while time.time() < end:
        value = test()
        if value:
            return value
        time.sleep(every)
    return None


def record(text):
    STATE.mkdir(mode=0o700, exist_ok=True)
    path = STATE / "log.txt"
    with open(path, "a", encoding="utf-8") as f:
        f.write(f"{datetime.now():%Y-%m-%d %H:%M:%S} {text}\n")
    if not WINDOWS:
        path.chmod(0o600)


def restart(s):
    """('ok'|'check'|'left'|'failed', text)

    check = restarted but needs a look, left = the original session was not touched
    """
    pane, kind = s["pane"], s["kind"]
    now = herdr("agent", "get", pane).get("agent") or {}
    procs, shell_pid = foreground(pane)
    pid, argv = agent_process(procs, kind)
    if now.get("agent_status") not in READY or pid != s["pid"]:
        return "left", tr("skipped: its state just changed")
    if session_id(kind, now, argv) != s["id"]:
        return "left", tr("skipped: its conversation just changed")
    screen = read_screen(pane)
    if not s.get("accept_draft") and typed_text(screen):
        return "left", tr("skipped: text was just typed into it")
    state = session_state(kind, s["id"], screen)
    new = resume_argv(kind, s["id"], argv, s["path"], state)
    record(tr("{pane} restarting. Recovery command: {cmd}", pane=pane, cmd=shlex.join(new)))

    # Enter could send text left in the input box, so only Ctrl+C is used.
    for _ in range(2):
        for _ in range(2):
            herdr("pane", "send-keys", pane, "ctrl+c")
            time.sleep(0.3)
        if wait(lambda: not alive(pid), 8):
            break
    else:
        herdr("pane", "send-keys", pane, "esc", check=False)  # close an exit dialog that may be open
        return "left", tr("did not exit, left as it is")

    def at_shell():
        try:
            procs, _ = foreground(pane)
        except RuntimeError:
            return None
        names = [base((p.get("argv") or [p.get("name", "")])[0]) for p in procs]
        return names[0] if names and all(n in SHELLS for n in names) else None

    shell = wait(at_shell, 15)
    line = command_line(new, shell)
    if not shell:
        return "failed", tr("the shell did not come back. Run it yourself: {cmd}", cmd=line)
    time.sleep(0.5)
    script = None
    if len(line.encode()) > 900 and shell != "cmd":  # a terminal that is not ready cuts long lines
        STATE.mkdir(mode=0o700, exist_ok=True)
        script = STATE / f"run-{re.sub(r'[^A-Za-z0-9]', '_', pane)}{'.ps1' if WINDOWS else '.sh'}"
        script.write_text(line + "\n", encoding="utf-8-sig" if WINDOWS else "utf-8")
        if not WINDOWS:
            script.chmod(0o600)
        sent = ". " + command_line([str(script)], shell).replace("& ", "", 1)
    else:
        sent = line
    herdr("pane", "run", pane, sent)

    def started():
        try:
            new_pid, _ = agent_process(foreground(pane)[0], kind)
        except RuntimeError:
            return None
        return new_pid if new_pid and new_pid != pid else None

    def settled():
        status = (herdr("agent", "get", pane, check=False).get("agent") or {}).get("agent_status")
        return status if status in (*READY, "blocked") else None

    new_pid = wait(started, 30)
    status = wait(settled, 45) if new_pid else None
    if not new_pid or not alive(new_pid):
        return "failed", tr("did not start again. Run it yourself: {cmd}", cmd=line)
    if script:
        script.unlink()
    record(tr("{pane} restarted (pid {old} -> {new})", pane=pane, old=pid, new=new_pid))
    if s["name"]:  # herdr clears the name when the agent exits
        herdr("agent", "rename", pane, s["name"], check=False)
        if (herdr("agent", "get", pane, check=False).get("agent") or {}).get("name") != s["name"]:
            return "check", tr("{v}  (could not restore the agent name '{name}')", v=s["version"], name=s["name"])
    if status == "blocked":
        return "check", tr("{v}  (restarted, but it is asking a question: please answer it)", v=s["version"])
    if kind == "claude" and state.get("mode"):
        shown = lambda: session_state(kind, s["id"], read_screen(pane)).get("mode") == state["mode"]
        if not wait(shown, 8):
            return "check", tr("{v}  (permission mode differs, it was: {mode})", v=s["version"], mode=state["mode"])
    return "ok", s["version"]


def step_sessions(args, summary):
    if not shutil.which("herdr"):
        return skip(tr("herdr is not installed, skipped"))
    try:
        sessions = find_sessions(args.pane, args.force)
    except RuntimeError as e:
        bad(tr("could not connect to herdr: {e}", e=e))
        summary["failed"].append(tr("session check"))
        return
    old = [s for s in sessions if s["state"] == "old"]
    unknown = [s for s in sessions if s["state"] == "unknown"]
    current = len(sessions) - len(old) - len(unknown)

    def show():
        for n, s in enumerate(old, 1):
            mark = "[x]" if s["pick"] else "[ ]"
            print(f"  {n:3} {mark} {pad(s['pane'], 8)} {pad(s['kind'], 7)} {pad(s['version'], 20)} "
                  f"{pad(s['label'], 34)} {s['note']}".rstrip())

    show()
    for s in unknown:
        skip(tr("{name}: {v} (left alone)", name=f"{s['pane']} {s['kind']}", v=s["version"]))
    print("  " + tr("{n} up to date, {old} on an old version", n=current, old=len(old))
          + (tr(", {n} unknown", n=len(unknown)) if unknown else ""))
    _, integrations = capture(["herdr", "integration", "status"], 20)
    for kind in re.findall(r"^(claude|codex): outdated", integrations, re.M):
        skip(tr("herdr's {kind} integration is outdated. To update: herdr integration install {kind}", kind=kind))
    if not old or args.check:
        return
    while not args.yes:
        answer = ask(tr("Enter: restart   numbers (1 3 5-7): select/deselect   q: cancel >"), "")
        if answer in ("q", "n"):
            return skip(tr("session restart skipped"))
        if not answer:
            break
        for n in parse_numbers(answer, len(old)) or []:
            s = old[n - 1]
            if s["note"] == tr(DRAFT):
                s["pick"] = s["accept_draft"] = not s["pick"]
                if s["pick"]:
                    print("  " + tr("Note: the unsent text in {pane} will be lost", pane=s["pane"]))
            elif s["note"] and s["note"] not in (tr(BACKGROUND), tr(NO_MODE)):
                print("  " + tr("{pane} cannot be selected: {note}", pane=s["pane"], note=s["note"]))
            else:
                s["pick"] = not s["pick"]
        show()
    for i, s in enumerate(old):
        if not s["pick"]:
            summary["skipped"] += 1
            skip(f"{pad(s['pane'], 8)} {s['kind']}  {s['note'] or tr('not selected')}")
            continue
        try:
            result, detail = restart(s)
        except RuntimeError as e:
            result, detail = "failed", str(e)
        if result in ("ok", "check"):
            summary["restarted"] += 1
            if result == "check":
                summary["check"].append(s["pane"])
            ok(f"{pad(s['pane'], 8)} {pad(s['kind'], 7)} {detail}")
        elif result == "left":
            summary["skipped"] += 1
            skip(f"{pad(s['pane'], 8)} {s['kind']}  {detail}")
        else:
            summary["failed"].append(s["pane"])
            record(tr("{pane} failed: {detail}", pane=s["pane"], detail=detail))
            bad(f"{pad(s['pane'], 8)} {s['kind']}  {detail}")
            rest = sum(x["pick"] for x in old[i + 1:])
            if rest:
                print("  " + tr("The remaining {n} are not restarted, so the problem is not repeated", n=rest))
                summary["skipped"] += rest
            break


# ---------------------------------------------------------------- main

def main():
    global KOREAN
    pre = argparse.ArgumentParser(add_help=False)
    pre.add_argument("--lang")
    KOREAN = language(pre.parse_known_args()[0].lang) == "ko"
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser(prog="update-itda", usage=tr("update-itda [restart | lang en|ko] [options]"), description=tr(__doc__),
                                 formatter_class=argparse.RawDescriptionHelpFormatter, add_help=False)
    ap._positionals.title, ap._optionals.title = tr("commands"), tr("options")
    ap.add_argument("what", nargs="?", choices=["all", "restart", "lang"], default="all", metavar="restart",
                    help=tr("restart sessions only (without it: also update packages and Claude/Codex)"))
    ap.add_argument("value", nargs="?", metavar="lang en|ko", help=tr("set the language: en or ko (remembered)"))
    ap.add_argument("--help", "-h", action="help", help=tr("show this help"))
    ap.add_argument("--check", action="store_true", help=tr("look only, change nothing"))
    ap.add_argument("--yes", "-y", action="store_true", help=tr("answer every question with its default"))
    ap.add_argument("--pane", action="append", metavar="ID", help=tr("only this pane (can be repeated)"))
    ap.add_argument("--force", action="store_true", help=tr("also restart sessions that are up to date"))
    ap.add_argument("--lang", metavar="en|ko", help=tr("language for this run only: en or ko"))
    args = ap.parse_args()
    if args.what == "lang":
        return step_language(args.value)
    if args.value:
        ap.error(tr("{name}: only after lang", name=args.value))
    summary = {"upgraded": 0, "restarted": 0, "skipped": 0, "failed": [], "check": []}
    steps = [(tr("AI sessions (herdr)"), step_sessions)]
    if args.what == "all":
        steps = [(tr("Packages ({name})", name="winget" if WINDOWS else "Homebrew"), step_packages),
                 ("Claude · Codex", step_tools)] + steps
    try:
        for n, (name, run) in enumerate(steps, 1):
            title(n, len(steps), name + (tr(" - check only") if args.check else ""))
            run(args, summary)
    except KeyboardInterrupt:
        print("\n  " + tr("Stopped. If a session was being restarted, its recovery command is here:"))
        print(f"  {STATE / 'log.txt'}")
        return 130
    if args.check:
        print("\n" + tr("Checked only. Nothing was changed."))
        return 0
    print("\n" + color("1", tr("Done")) + "  " + tr(
        "{up} upgraded · {again} restarted · {skipped} skipped · {failed} failed", up=summary["upgraded"],
        again=summary["restarted"], skipped=summary["skipped"], failed=len(summary["failed"])))
    if summary["check"]:
        print("  " + tr("Please check: ") + ", ".join(summary["check"]))
    if summary["failed"]:
        print("  " + tr("Failed: ") + ", ".join(summary["failed"]))
        record(tr("Failed items: ") + ", ".join(summary["failed"]))
    return 1 if summary["failed"] else 0


if __name__ == "__main__":
    try:
        code = main()
        sys.stdout.flush()
    except BrokenPipeError:  # output cut short, e.g. by `| head`
        os.dup2(os.open(os.devnull, os.O_WRONLY), sys.stdout.fileno())
        code = 1
    sys.exit(code)
