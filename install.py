#!/usr/bin/env python3
"""Install the portable Codex preferences in WSL, preserving machine-local state."""

import argparse
from datetime import datetime
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile

try:
    import tomllib
except ModuleNotFoundError:  # Ubuntu 22.04
    try:
        import tomli as tomllib
    except ModuleNotFoundError:
        sys.exit("需要 Python 3.11+，旧版 Ubuntu 可运行 sudo apt install python3-tomli。")

ROOT = Path(__file__).resolve().parent
CONTEXT = {"model_catalog_json", "model_context_window", "model_auto_compact_token_limit"}
KEYBOARD = "CODEX_TUI_DISABLE_KEYBOARD_ENHANCEMENT"


def render(home, stock):
    """Only substitute inside the template. Never expand strings from the user's TOML."""
    template = (ROOT / "config.toml.in").read_text(encoding="utf-8")
    path = json.dumps(str(home), ensure_ascii=False)[1:-1]
    if stock:
        template = "".join(
            line for line in template.splitlines(keepends=True)
            if line.partition("=")[0].strip() not in CONTEXT
        )
    return template.replace("@CODEX_HOME@", path)


def merge_config(original, template, stock):
    """Edit ordinary assignments in place. A second parse guards unrelated settings."""
    if not original.strip():
        return template
    values = tomllib.loads(template)
    sections = {k: v for k, v in values.items() if isinstance(v, dict)}
    sections[""] = {k: v for k, v in values.items() if not isinstance(v, dict)}

    expected = tomllib.loads(original)
    missing = {}
    for name, items in sections.items():
        table = expected.setdefault(name, {}) if name else expected
        if not isinstance(table, dict):
            raise ValueError(f"原配置中的 {name} 不是 TOML 表，无法安全合并。")
        missing[name] = [k for k in items if k not in table]
        table.update(items)
    if stock:
        for key in CONTEXT:
            expected.pop(key, None)

    # The managed values are strings, numbers, booleans and string arrays.
    def assignment(section, key):
        return f"{key} = {json.dumps(sections[section][key], ensure_ascii=False)}\n"

    lines = iter(original.splitlines(keepends=True))
    section = ""
    seen = {section}
    out = [assignment(section, k) for k in missing[section]]
    for line in lines:
        if line.lstrip().startswith("["):
            match = re.fullmatch(r"\s*\[\s*([\w-]+)\s*\]\s*(?:#.*)?", line.rstrip())
            section = match[1] if match else None
            out.append(line)
            if section in sections:
                seen.add(section)
                if not line.endswith("\n"):
                    out.append("\n")
                out.extend(assignment(section, k) for k in missing[section])
            continue
        key = line.partition("=")[0].strip()
        remove = stock and section == "" and key in CONTEXT
        if not remove and key not in sections.get(section, {}):
            out.append(line)
            continue
        # A local array (for example status_line) can span several lines.
        while True:
            try:
                previous = tomllib.loads(line)
                break
            except tomllib.TOMLDecodeError:
                more = next(lines, None)
                if more is None:
                    raise ValueError("无法解析现有的多行设置，未写入文件。")
                line += more
        if not remove:
            out.append(line if previous[key] == sections[section][key] else assignment(section, key))

    for name in sections:
        if name not in seen:
            out.append(f"\n[{name}]\n")
            out.extend(assignment(name, k) for k in sections[name])
    result = "".join(out)
    if tomllib.loads(result) != expected:
        raise ValueError("配置包含无法无损合并的 TOML 写法，未写入文件。")
    return result


def prepare(home, stock):
    """Generate model metadata locally and validate the final TOML in a disposable home."""
    config = home / "config.toml"
    source = config.read_bytes() if config.exists() else b""
    text = merge_config(source.decode("utf-8"), render(home, stock), stock)
    prefs = tomllib.loads(text)
    files = {}
    with tempfile.TemporaryDirectory(prefix="codex-setup-") as tmp:
        stage = Path(tmp)
        env = dict(os.environ, CODEX_HOME=tmp, HOME=tmp)
        codex = shutil.which("codex")
        if not codex:
            raise ValueError("请先在 WSL 中安装 Codex CLI，并确认 codex --version 可用。")

        def cli(*args):
            result = subprocess.run(
                [codex, *args], env=env, cwd=stage, capture_output=True, timeout=30
            )
            if result.returncode:
                raise ValueError(f"Codex 检查失败（{' '.join(args)}）。请检查 CLI 版本和现有配置。")
            return result.stdout

        check = text
        if not stock:
            catalog = json.loads(cli("debug", "models", "--bundled"))
            model = next((m for m in catalog["models"] if m["slug"] == prefs["model"]), None)
            if not model:
                raise ValueError("CLI 内置目录缺少目标模型。请更新 CLI 或使用 --stock-context。")
            model["context_window"] = model["max_context_window"] = prefs["model_context_window"]
            destination = Path(prefs["model_catalog_json"])
            files[destination] = (json.dumps(catalog, ensure_ascii=False, indent=2) + "\n").encode()
            staged = stage / destination.name
            staged.write_bytes(files[destination])
            check = text.replace(
                json.dumps(str(destination), ensure_ascii=False), json.dumps(str(staged))
            )
        (stage / "config.toml").write_text(check, encoding="utf-8")
        cli("app-server", "--strict-config", "--print-startup-config")

    files[home / "notify-windows.py"] = (ROOT / "notify-windows.py").read_bytes()
    files[config] = text.encode()
    return files, source


def write_file(path, content, stamp):
    """Keep the previous file private and replace the destination atomically."""
    path.parent.mkdir(parents=True, mode=0o700, exist_ok=True)
    if path.exists():
        backup = path.with_name(f"{path.name}.bak-{stamp}")
        with backup.open("xb") as stream:
            stream.write(path.read_bytes())
        print(f"备份  {backup}")
    temp = None
    try:
        with tempfile.NamedTemporaryFile(dir=path.parent, delete=False) as stream:
            temp = Path(stream.name)
            stream.write(content)
        temp.replace(path)
    finally:
        if temp is not None:
            temp.unlink(missing_ok=True)
    print(f"写入  {path}")


def main():
    parser = argparse.ArgumentParser(description="将 Codex CLI 设置安装到当前 WSL 用户目录。")
    parser.add_argument("--dry-run", action="store_true", help="仅检查配置和列出变更")
    parser.add_argument("--stock-context", action="store_true", help="移除三个自定义窗口参数，采用模型默认值")
    parser.add_argument("--no-fish", action="store_true", help="保留现有 Fish 环境，不设置补全和键盘变量")
    args = parser.parse_args()

    os.umask(0o077)
    home = Path(os.getenv("CODEX_HOME") or Path.home() / ".codex").expanduser().resolve()
    config = home / "config.toml"
    if config.is_symlink() or (config.exists() and not config.is_file()):
        raise ValueError(f"请检查目标配置，预期为普通文件 {config}")
    files, original = prepare(home, args.stock_context)
    if not args.no_fish:
        fish = shutil.which("fish")
        if not fish:
            raise ValueError("未找到 Fish。请先安装 fish，或加 --no-fish 跳过。")
        config_dir = Path(os.getenv("XDG_CONFIG_HOME") or Path.home() / ".config") / "fish"
        completion = config_dir / "completions" / "codex.fish"
        startup = config_dir / "config.fish"
        if startup.is_file() and re.search(
            r"(?m)^\s*codex completion fish\s*\|\s*source\s*$", startup.read_text(encoding="utf-8")
        ):
            print("已有 Fish 补全，跳过重复加载。")
        else:
            files[completion] = (ROOT / "fish" / "codex.fish").read_bytes()
            subprocess.run([fish, "--no-config", "--no-execute"], input=files[completion], check=True)

    changes = {}
    for path, data in files.items():
        if path.is_symlink() or (path.exists() and not path.is_file()):
            raise ValueError(f"请先检查目标路径（符号链接或非普通文件） {path}")
        if not path.exists() or path.read_bytes() != data:
            changes[path] = data
            print("将更新" if path.exists() else "将创建", path)
    if not changes:
        print("配置文件已是最新。")
    if not args.no_fish:
        print(f"Fish 通用环境变量  {KEYBOARD}=0")
    if args.dry_run:
        print("检查完成。未修改用户配置。")
        return

    if (config.read_bytes() if config.exists() else b"") != original:
        raise ValueError("安装期间 config.toml 已变动，请重新运行。")
    stamp = datetime.now().strftime("%Y%m%d-%H%M%S-%f")
    for path, data in changes.items():
        write_file(path, data, stamp)
    if not args.no_fish:
        subprocess.run([fish, "-c", f"set -Ux {KEYBOARD} 0"], check=True)
        verify = subprocess.run(
            [fish, "-c", f'set -qUx {KEYBOARD}; and test "${KEYBOARD}" = 0'],
            env={k: v for k, v in os.environ.items() if k != KEYBOARD},
        )
        if verify.returncode:
            raise ValueError(f"文件已安装，但 Fish 变量未生效。请在 Fish 检查 set -S {KEYBOARD}。")
        print("请新开 Fish 终端，运行 codex。")
    else:
        print("请重新启动 codex。")


if __name__ == "__main__":
    try:
        main()
    except (OSError, ValueError, subprocess.SubprocessError) as exc:
        sys.exit(f"安装失败。{exc}")
