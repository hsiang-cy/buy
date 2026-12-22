"""One-step setup CLI: configures .mcp.json and installs the shopee-compare skill."""

from __future__ import annotations

import json
import shutil
import sys
from pathlib import Path
from typing import Any

from shopee_mcp.browser import PROJECT_ROOT


def _resolve_target_dir(args: list[str]) -> Path:
    if args:
        return Path(args[0]).expanduser().resolve()
    if PROJECT_ROOT.name == ".shopee-mcp":
        return PROJECT_ROOT.parent.resolve()
    return Path.cwd().resolve()


def _upsert_mcp_json(target_dir: Path) -> Path:
    mcp_path = target_dir / ".mcp.json"
    data: dict[str, Any] = {}
    if mcp_path.is_file():
        try:
            loaded = json.loads(mcp_path.read_text(encoding="utf-8"))
            if isinstance(loaded, dict):
                data = loaded
        except Exception:
            data = {}

    servers = data.get("mcpServers")
    if not isinstance(servers, dict):
        servers = {}
        data["mcpServers"] = servers

    servers["shopee"] = {
        "command": "uv",
        "args": [
            "--directory",
            PROJECT_ROOT.as_posix(),
            "run",
            "shopee-mcp",
        ],
        "env": {
            "SHOPEE_DOMAIN": "shopee.tw",
            "SHOPEE_LOCALE": "zh-TW",
            "SHOPEE_HEADLESS": "true",
            "SHOPEE_INCLUDE_IMAGES": "false",
        },
    }

    mcp_path.write_text(json.dumps(data, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return mcp_path


def _install_skill(target_dir: Path) -> Path | None:
    src_skill = PROJECT_ROOT / ".agents" / "skills" / "shopee-compare" / "SKILL.md"
    if not src_skill.is_file():
        return None
    dst_skill = target_dir / ".agents" / "skills" / "shopee-compare" / "SKILL.md"
    if src_skill.resolve() == dst_skill.resolve():
        return dst_skill
    dst_skill.parent.mkdir(parents=True, exist_ok=True)
    shutil.copy2(src_skill, dst_skill)
    return dst_skill


def main() -> None:
    target_dir = _resolve_target_dir(sys.argv[1:])
    target_dir.mkdir(parents=True, exist_ok=True)

    mcp_path = _upsert_mcp_json(target_dir)
    skill_path = _install_skill(target_dir)

    print(f"[shopee-setup] Configured MCP: {mcp_path}")
    if skill_path is not None:
        print(f"[shopee-setup] Installed skill: {skill_path}")
    print("[shopee-setup] Next step: run `uv run shopee-login` to sign in once.")


if __name__ == "__main__":
    main()
