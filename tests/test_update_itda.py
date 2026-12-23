"""python3 -m unittest discover tests"""
import ast
import json
import os
import re
import sys
import tempfile
import unittest
from unittest import mock

sys.path.insert(0, os.path.dirname(os.path.dirname(os.path.abspath(__file__))))
import update_itda


def flat(groups):
    return [t for g in groups for t in g]


class CurrentState(unittest.TestCase):
    QUIET = ["-c", "check_for_update_on_startup=false"]

    def test_conversation_id(self):
        i = "01a28820-f7f3-7a63-990d-6c4ffb34d0d5"
        self.assertEqual(update_itda.conversation_id({}, ["codex", "-c", "a=b", "resume", i, "--yolo"]), i)
        self.assertEqual(update_itda.conversation_id({"agent_session": {"value": "new"}}, ["codex", "resume", i]), "new")
        self.assertIsNone(update_itda.conversation_id({}, ["claude", "--resume"]))

    def claude(self, argv, **now):
        return flat(update_itda.current_options("claude", ["claude", *argv], now))

    def codex(self, argv, **now):
        return flat(update_itda.current_options("codex", ["codex", *argv], now))

    def test_permissions_never_widen(self):
        got = self.claude(["--dangerously-skip-permissions"], mode="plan")
        self.assertEqual(got, ["--allow-dangerously-skip-permissions", "--permission-mode", "plan"])
        self.assertEqual(self.claude(["--permission-mode", "auto"], mode="manual"), ["--permission-mode", "manual"])
        self.assertEqual(self.codex(["--yolo"], approval="on-request", sandbox="read-only"), self.QUIET)
        self.assertEqual(self.codex(["-a", "never", "-c", "sandbox_mode=danger-full-access", "-c", "x=1"],
                                    approval="on-request"), ["-c", "x=1", *self.QUIET])

    def test_unchanged_options_stay(self):
        self.assertEqual(self.codex(["--yolo"], approval="never", sandbox="danger-full-access"), ["--yolo", *self.QUIET])
        self.assertEqual(self.codex(self.QUIET), self.QUIET)
        self.assertEqual(self.claude(["--model", "opus[1m]"], model="claude-opus-5-5"), ["--model", "opus[1m]"])

    def test_changed_model_is_left_to_the_agent(self):
        self.assertEqual(self.claude(["--model", "haiku"], model="claude-opus-5-5"), [])

    def test_mode_is_read_from_the_status_line_only(self):
        screen = "we turned plan mode on today\n\x1b[2m  ⏵⏵ accept edits on\x1b[0m (shift+tab to cycle)"
        self.assertEqual(update_itda.session_state("claude", "no-such-id", screen)["mode"], "acceptEdits")

    @unittest.skipIf(update_itda.WINDOWS, "unix shells")
    def test_pane_that_closes_with_the_agent(self):
        table = {1: {"name": "-zsh", "cmd": "-zsh"}, 2: {"name": "/bin/zsh", "cmd": "/bin/zsh -lc claude"},
                 3: {"name": "claude", "cmd": "claude"}}
        self.assertEqual([update_itda.closes_with_agent(9, n, table) for n in (1, 2, 3)], [False, True, True])


class WrongFolder(unittest.TestCase):
    def test_codex_id_of_another_folder(self):
        with tempfile.TemporaryDirectory() as home:
            day = os.path.join(home, "sessions", "2026")
            os.makedirs(day)
            with open(os.path.join(day, "rollout-x-abc.jsonl"), "w", encoding="utf-8") as f:
                f.write(json.dumps({"type": "session_meta", "payload": {"cwd": home}}) + "\n")
            old = os.environ.get("CODEX_HOME")
            os.environ["CODEX_HOME"] = home
            try:
                self.assertFalse(update_itda.wrong_folder("codex", "abc", home))
                self.assertTrue(update_itda.wrong_folder("codex", "abc", day))
                self.assertFalse(update_itda.wrong_folder("codex", "missing", day))
                agent = {"cwd": home, "terminal_title_stripped": "my | talk | folder",
                         "agent_session": {"value": "id-of-another-pane"}}
                index = os.path.join(home, "session_index.jsonl")
                with open(index, "w", encoding="utf-8") as f:
                    f.write('{"id": "abc", "thread_name": "my | talk"}\n')
                self.assertEqual(update_itda.session_id("codex", agent, ["codex"]), "abc")
                self.assertIsNone(update_itda.session_id("codex", {**agent, "cwd": day}, ["codex"]))
                with open(index, "a", encoding="utf-8") as f:
                    f.write('{"id": "abc", "thread_name": "renamed"}\n')
                self.assertIsNone(update_itda.session_id("codex", agent, ["codex"]))
            finally:
                os.environ.pop("CODEX_HOME") if old is None else os.environ.update(CODEX_HOME=old)


class Options(unittest.TestCase):
    def test_prompt_and_session_flags_are_dropped(self):
        self.assertEqual(flat(update_itda.option_groups("claude", ["claude", "--model", "opus", "fix the bug"])),
                         ["--model", "opus"])
        self.assertEqual(flat(update_itda.option_groups("claude", ["claude", "--dangerously-skip-permissions", "--resume"])),
                         ["--dangerously-skip-permissions"])

    def test_codex_dash_c_is_config_not_continue(self):
        argv = ["codex", "-c", "a=b", "resume", "ID", "-a", "never", "do it"]
        self.assertEqual(flat(update_itda.option_groups("codex", argv)), ["-c", "a=b", "-a", "never"])

    def test_repeated_options_are_deduplicated(self):
        argv = ["claude", "--allowed-tools", "A", "B", "--allowed-tools", "A"]
        self.assertEqual(flat(update_itda.option_groups("claude", argv)), ["--allowed-tools", "A", "--allowed-tools", "B"])


class Quoting(unittest.TestCase):
    def test_shells(self):
        argv = ["claude", "it's", "a b"]
        self.assertEqual(update_itda.command_line(argv, "zsh"), "claude 'it'\"'\"'s' 'a b'")
        self.assertEqual(update_itda.command_line(argv, "pwsh"), "& 'claude' 'it''s' 'a b'")


class Judge(unittest.TestCase):
    def test_versions(self):
        state = lambda run, inst: update_itda.judge(run, inst, "claude", "/x/claude", 1)[0]
        self.assertEqual(state("2.1.99", "2.1.100"), "old")
        self.assertEqual(state("2.1.100", "2.1.100"), "current")
        self.assertEqual(state("2.1.101", "2.1.100"), "unknown")  # never downgrade

    def test_start_time_when_version_is_unknown(self):
        with tempfile.NamedTemporaryFile() as f:
            t = update_itda.file_time(f.name)
            self.assertEqual(update_itda.judge(None, "1.0.0", f.name, f.name, t - 60)[0], "old")
            self.assertEqual(update_itda.judge(None, "1.0.0", f.name, f.name, t + 60)[0], "current")
            other = os.path.join(os.path.dirname(f.name), "other", "codex")
            self.assertEqual(update_itda.judge(None, "1.0.0", other, f.name, t - 60)[0], "unknown")


class Draft(unittest.TestCase):
    def test_dim_suggestion_is_not_a_draft(self):
        self.assertEqual(update_itda.typed_text("\x1b[0m❯ \x1b[2m푸시해주세요\x1b[0m"), "")
        self.assertEqual(update_itda.typed_text("❯\xa0\x1b[7m \x1b[0m"), "")

    def test_typed_text_is_a_draft(self):
        self.assertEqual(update_itda.typed_text("❯ old prompt\nanswer\n\x1b[38;2;2;2;2m❯ \x1b[39m푸시해주세요"), "푸시해주세요")


class Winget(unittest.TestCase):
    def test_table(self):
        items = update_itda.parse_winget(
            "이름    장치 ID    버전   사용 가능   원본\n"
            "-----------------------------------------\n"
            "Python 3.14.7 (64-bit)    Python.Python.3.14   3.14.7   3.14.11   winget\n"
            "카카오톡                   Kakao.KakaoTalk      26.10.0  26.11.0   winget\n"
            "Tailscale                 Tailscale.Tailscale  1.1      1.2       winget\n"
            "34 업그레이드를 사용할 수 있습니다.\n")
        self.assertEqual([(i["id"], i["hold"]) for i in items],
                         [("Python.Python.3.14", True), ("Kakao.KakaoTalk", False), ("Tailscale.Tailscale", True)])

    def test_numbers(self):
        self.assertEqual(update_itda.parse_numbers("1 3-4", 5), {1, 3, 4})
        self.assertIsNone(update_itda.parse_numbers("9", 5))
        self.assertIsNone(update_itda.parse_numbers("n", 5))


class Language(unittest.TestCase):
    def test_every_message_is_translated(self):
        with open(update_itda.__file__, encoding="utf-8") as f:
            tree = ast.parse(f.read())
        calls = [n.args[0] for n in ast.walk(tree) if isinstance(n, ast.Call) and getattr(n.func, "id", "") == "tr"]
        used = {a.value if isinstance(a, ast.Constant) else getattr(update_itda, a.id) for a in calls}
        self.assertEqual(used, set(update_itda.KO))
        for en, ko in update_itda.KO.items():
            self.assertEqual(set(re.findall(r"{\w+}", en)), set(re.findall(r"{\w+}", ko)), en)

    def test_english_unless_chosen(self):
        with tempfile.TemporaryDirectory() as home, \
                mock.patch.object(update_itda, "STATE", update_itda.Path(home)), \
                mock.patch.object(update_itda, "SETTINGS", update_itda.Path(home) / "settings.json"), \
                mock.patch.dict(os.environ, LANG="ko_KR.UTF-8", LC_ALL="ko_KR.UTF-8"):
            os.environ.pop("UPDATE_ITDA_LANG", None)
            self.assertEqual(update_itda.language(), "en")  # the system language does not count
            update_itda.save_language("ko")
            self.assertEqual(update_itda.language(), "ko")
            self.assertEqual(update_itda.language("en"), "en")  # --lang wins
            with mock.patch.dict(os.environ, UPDATE_ITDA_LANG="en"):
                self.assertEqual(update_itda.language(), "en")
                self.assertEqual(update_itda.language("ko"), "ko")
            update_itda.save_language("en")
            self.assertEqual(update_itda.language(), "en")


class ToolCommand(unittest.TestCase):
    def command(self, kind, path):
        with mock.patch("os.path.realpath", lambda p: p):
            return update_itda.tool_command(kind, path)

    def test_uses_what_installed_it(self):
        self.assertEqual(self.command("codex", "/opt/homebrew/Caskroom/codex/0.179.0/bin/codex"),
                         ["brew", "upgrade", "--cask", "codex"])
        self.assertEqual(self.command("claude", "/opt/homebrew/Caskroom/claude-code@latest/2.1.0/claude"),
                         ["brew", "upgrade", "--cask", "claude-code@latest"])
        self.assertEqual(self.command("claude", r"C:\Users\me\AppData\Local\Microsoft\WinGet\Links\claude.exe")[:4],
                         ["winget", "upgrade", "--id", "Anthropic.ClaudeCode"])
        self.assertEqual(self.command("claude", "/home/me/.local/bin/claude")[-1], "update")


if __name__ == "__main__":
    unittest.main()
