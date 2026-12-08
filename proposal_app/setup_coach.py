"""Interactive, once-per-device registration for the teaching MCP."""
from pathlib import Path
import os
import shutil
from functools import lru_cache
import subprocess
import sys

if __package__:
    from .coach_mcp import ToolError
else:
    from coach_mcp import ToolError


@lru_cache(maxsize=1)
def packaged_codex_binary():
    if os.name != 'nt':
        return None
    try:
        result = subprocess.run(['powershell.exe', '-NoProfile', '-NonInteractive', '-Command',
            '(Get-AppxPackage -Name OpenAI.Codex | Select-Object -First 1).InstallLocation'],
            capture_output=True, text=True, timeout=8, creationflags=subprocess.CREATE_NO_WINDOW)
        location = result.stdout.strip()
        path = Path(location) / 'app/resources/codex.exe'
        return path if location and path.is_file() else None
    except (OSError, subprocess.SubprocessError):
        return None


def codex_binary():
    pinned = os.environ.get('PROPOSAL_CODEX_BINARY')
    if pinned:
        path = Path(pinned)
        if not path.is_file():
            raise ValueError('指定的 Codex 客户端不存在，请重新核对桌面版本。')
        return path
    packaged = packaged_codex_binary()
    if packaged:
        return packaged
    desktop = Path(os.environ.get("LOCALAPPDATA", "")) / "OpenAI" / "Codex" / "bin"
    candidates = sorted(desktop.glob("*/codex.exe"), key=lambda p: p.stat().st_mtime, reverse=True)
    if candidates:
        return candidates[0]
    return shutil.which("codex.cmd" if os.name == "nt" else "codex")


def main():
    raise ToolError("本地安装器和 stdio MCP 已退役。请打开官方 /agent.md，配置 Remote MCP 并由本人完成 OAuth 授权。")


if __name__ == "__main__":
    try:
        main()
    except (ToolError, OSError, ValueError, subprocess.CalledProcessError) as error:
        sys.exit(str(error))
