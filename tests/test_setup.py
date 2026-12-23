"""Run with python3 -m unittest discover -s tests -v. No sign-in or real toast."""

import json
import os
from pathlib import Path
import runpy
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

try:
    import tomllib
except ModuleNotFoundError:
    import tomli as tomllib

REPO = Path(__file__).resolve().parents[1]
KEY = "CODEX_TUI_DISABLE_KEYBOARD_ENHANCEMENT"


class InstallTests(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory(prefix='家用 PC "WSL" ')
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.env = {
            "HOME": tmp.name, "PATH": os.environ["PATH"], "LANG": "C.UTF-8",
            "TERM": "xterm-256color", "TERM_PROGRAM": "vscode",
        }
        self.base = self.home / ".codex"
        self.config = self.base / "config.toml"

    def cmd(self, *args, ok=True):
        result = subprocess.run(
            args, cwd=self.home, env=self.env, capture_output=True, text=True, timeout=40
        )
        self.assertEqual(result.returncode == 0, ok, result.stdout + result.stderr)
        return result.stdout

    def install(self, *args, ok=True):
        return self.cmd(sys.executable, "-I", REPO / "install.py", *args, ok=ok)

    def read(self):
        return tomllib.loads(self.config.read_text(encoding="utf-8"))

    def test_new_pc_and_reinstall(self):
        self.install("--dry-run")
        self.assertFalse(self.base.exists())
        self.assertFalse((self.home / ".config").exists())
        self.install()
        prefs = self.read()
        self.assertEqual(prefs["notify"], ["/usr/bin/python3", "-I", str(self.base / "notify-windows.py")])
        self.assertEqual((self.base / "notify-windows.py").read_bytes(), (REPO / "notify-windows.py").read_bytes())
        self.assertNotIn("projects", prefs)
        self.assertNotIn("agent-turn-complete", prefs["tui"]["notifications"])
        self.assertEqual(prefs["model_auto_compact_token_limit"], 900000)
        bundled = json.loads(self.cmd("codex", "debug", "models", "--bundled"))
        model = next(m for m in bundled["models"] if m["slug"] == prefs["model"])
        model["context_window"] = model["max_context_window"] = 1050000
        catalog = Path(prefs["model_catalog_json"])
        self.assertEqual(catalog.parent, self.base)
        self.assertEqual(json.loads(catalog.read_bytes()), bundled)
        self.assertEqual(self.config.stat().st_mode & 0o777, 0o600)
        self.cmd("codex", "app-server", "--strict-config", "--print-startup-config")
        self.assertEqual(self.cmd("fish", "-c", "printenv " + KEY).strip(), "0")
        self.assertIn("--profile", self.cmd("fish", "-c", 'complete -C "codex --pro"'))
        self.install()
        self.assertFalse(list(self.home.rglob("*.bak-*")))

    def test_preserve_machine_settings_and_back_up(self):
        self.base = self.home / "other codex"
        self.env["CODEX_HOME"] = str(self.base)
        self.base.mkdir()
        self.config = self.base / "config.toml"
        original = b'''# local settings
web_search = "disabled"
model_context_window = 65536
[tui]
theme = "catppuccin-mocha"
status_line = [
    "current-dir",
    "context-remaining"
]
[tui.presets.3]
input = "/diff"
label = "diff"
[projects."/local/project"]
trust_level = "trusted"
[features]
shell_snapshot = true
'''
        self.config.write_bytes(original)
        self.install("--no-fish")
        data = self.read()
        old = tomllib.loads(original.decode())
        self.assertEqual(data["projects"], old["projects"])
        self.assertEqual(data["tui"]["presets"], old["tui"]["presets"])
        self.assertEqual(data["tui"]["theme"], old["tui"]["theme"])
        self.assertTrue(data["features"]["shell_snapshot"])
        self.assertEqual(data["web_search"], "live")
        self.assertEqual(data["notify"][-1], str(self.base / "notify-windows.py"))
        backups = list(self.base.glob("config.toml.bak-*"))
        self.assertEqual(len(backups), 1)
        self.assertEqual(backups[0].read_bytes(), original)
        self.assertEqual(backups[0].stat().st_mode & 0o777, 0o600)
        self.assertFalse((self.home / ".config/fish").exists())
        self.install("--no-fish", "--stock-context")
        stock = self.read()
        for name in ("model_catalog_json", "model_context_window", "model_auto_compact_token_limit"):
            self.assertNotIn(name, stock)
        self.assertEqual(stock["projects"], old["projects"])
        self.install("--no-fish", "--stock-context")
        self.assertEqual(len(list(self.base.glob("config.toml.bak-*"))), 2)

    def test_existing_fish_completion(self):
        folder = self.home / "fish-home"
        self.env["XDG_CONFIG_HOME"] = str(folder)
        startup = folder / "fish/config.fish"
        startup.parent.mkdir(parents=True)
        original = "codex completion fish | source\n"
        startup.write_text(original)
        self.install("--stock-context")
        self.assertEqual(startup.read_text(), original)
        self.assertFalse((startup.parent / "completions/codex.fish").exists())
        self.assertEqual(self.cmd("fish", "-c", "printenv " + KEY).strip(), "0")
        self.assertFalse(list(self.base.glob("models*.json")))

    def test_invalid_toml_aborts_before_writes(self):
        self.base.mkdir()
        self.config.write_text("model = [")
        self.install(ok=False)
        self.assertEqual(self.config.read_text(), "model = [")
        self.assertEqual(list(self.base.iterdir()), [self.config])
        self.assertFalse((self.home / ".config/fish").exists())


class ToastTests(unittest.TestCase):
    def test_only_completion_event_passes_fixed_text_to_powershell(self):
        notify = runpy.run_path(str(REPO / "notify-windows.py"))["main"]
        with patch("os.execv") as launch, patch("shutil.which", return_value="powershell.exe"):
            for data in ["", "null", "[]", "{}", '{"type":"approval-requested"}', '{"type":"async-question"}']:
                notify([data])
            launch.assert_not_called()
            notify([json.dumps({"type": "agent-turn-complete", "input-messages": ["LOCAL_ONLY"],
                                "last-assistant-message": "LOCAL_ONLY", "cwd": "LOCAL_ONLY"})])
            launch.assert_called_once()
            argv = launch.call_args.args[1]
            self.assertEqual(argv[1:-1], ["-NoProfile", "-NonInteractive", "-Command"])
            self.assertNotIn("LOCAL_ONLY", repr(argv))
            self.assertEqual(argv[-1].count("Codex 本轮已完成"), 1)
            notify(["--test"])
            self.assertEqual(launch.call_args.args[1], argv)
