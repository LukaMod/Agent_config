"""Show a fixed toast for a completed Codex turn in WSL."""

import json
import os
from pathlib import Path
import shutil
import sys


# Keep all conversation data on the Linux side, including the PowerShell argv.
TOAST = r"""
$ErrorActionPreference = 'Stop'
$app = '{1AC14E77-02E7-4E5D-B744-2EB1AE5198B7}\WindowsPowerShell\v1.0\powershell.exe'
$manager = [Windows.UI.Notifications.ToastNotificationManager, Windows.UI.Notifications, ContentType=WindowsRuntime]
$xml = [Windows.Data.Xml.Dom.XmlDocument, Windows.Data.Xml.Dom.XmlDocument, ContentType=WindowsRuntime]::new()
$xml.LoadXml("<toast><visual><binding template='ToastGeneric'><text>Codex 本轮已完成</text></binding></visual></toast>")
$toast = [Windows.UI.Notifications.ToastNotification, Windows.UI.Notifications, ContentType=WindowsRuntime]::new($xml)
$toast.Group = 'CodexCLI'
$manager::CreateToastNotifier($app).Show($toast)
"""


def main(args):
    if args != ["--test"]:
        if len(args) != 1:
            return
        try:
            event = json.loads(args[0])
        except ValueError:
            return
        if not isinstance(event, dict) or event.get("type") != "agent-turn-complete":
            return

    powershell = "/mnt/c/Windows/System32/WindowsPowerShell/v1.0/powershell.exe"
    if not Path(powershell).is_file():
        powershell = shutil.which("powershell.exe")
    if not powershell:
        raise SystemExit("WSL 找不到 powershell.exe，请检查 Windows 互操作和磁盘挂载。")
    os.execv(powershell, [powershell, "-NoProfile", "-NonInteractive", "-Command", TOAST])


if __name__ == "__main__":
    main(sys.argv[1:])
