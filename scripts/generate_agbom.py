#!/usr/bin/env python3
"""生成 AgBOM-lite（Agent Bill of Materials）：agbom.json。

动机（前沿依据）：
  * NSA MCP 安全指南（2026-05）第 2 条：工具清单钉住——对注册服务器的工具定义
    做指纹，定义变化必须可检出（rug-pull / MCPoison 类攻击的防线）。
  * CycloneDX ASBOM 提案（specification discussion #940）与 OWASP Agent Control
    Standard 的 AgBOM：包级 SBOM 描述不了"一个 agent 由什么组成"，需要
    agent 级清单（模型无关、工具、数据源、策略）。本文件是该方向的轻量实现：
    不等待规范定稿，先把"工具指纹 + 数据源指纹 + 策略声明"做成机器可读事实。

确定性输出：时间戳固定为发布日，serialNumber 由内容哈希派生；
CI 用 --check 验证已提交文件与代码零漂移。

用法：
    python scripts/generate_agbom.py            # 写 agbom.json
    python scripts/generate_agbom.py --check    # 只校验已提交文件是否一致
"""
from __future__ import annotations

import argparse
import hashlib
import json
import sys
import uuid
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from interface_atlas import mcp_server, service  # noqa: E402
from interface_atlas import l1_clauses  # noqa: E402

OUT = ROOT / "agbom.json"
RELEASE_TIMESTAMP = "2026-12-31T00:00:00Z"


def _fp(obj) -> str:
    blob = json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def build_agbom() -> dict:
    meta = service.meta()
    tools = sorted(
        (
            {
                "name": t["name"],
                "description_sha256": _fp(t["description"]),
                "inputSchema_sha256": _fp(t["inputSchema"]),
                "inputKeysClosed": t["inputSchema"].get("additionalProperties") is False,
            }
            for t in mcp_server._TOOLS
        ),
        key=lambda t: t["name"],
    )
    body = {
        "format": "AgBOM-lite",
        "formatVersion": "0.1",
        "spec": {
            "purpose": "Agent 级物料清单：工具定义指纹 + 数据源指纹 + 部署策略声明",
            "references": [
                "NSA CSI_MCP_SECURITY（2026-05）：工具清单钉住（tool inventory pinning）",
                "CycloneDX ASBOM 提案（CycloneDX/specification discussion #940，2026-05）",
                "OWASP Agent Control Standard / AAIF wg-security-and-privacy 草案（2026-11）",
            ],
        },
        "metadata": {
            "timestamp": RELEASE_TIMESTAMP,
            "tools": [{"vendor": "interface-atlas", "name": "generate_agbom.py",
                       "version": "1.0"}],
        },
        "agent": {
            "name": "interface-atlas",
            "version": meta["version"],
            "entryPoint": "python -m interface_atlas.mcp_server",
            "transport": "stdio（newline-delimited JSON-RPC）",
            "networkEgress": False,
            "filesystemWrite": False,
            "multiTenant": False,
        },
        "tools": tools,
        "dataSources": [
            {"name": "evidence-atlas", "entries": meta["evidence_count"],
             "fingerprint": meta["evidence_fingerprint"]},
            {"name": "l1-clauses", "pinnedRef": l1_clauses.PINNED_REF},
        ],
        "policies": [
            "read-only：工具只读，无写文件 / shell / 网络出站",
            "input-keys-whitelisted：全部 inputSchema additionalProperties: false 且服务端执行",
            "boundary-declared：每个工具描述含能力边界声明",
            "response-meta：每次响应带版本 + 证据指纹 + 边界声明（EU AI Act Art.50 映射）",
        ],
    }
    digest = hashlib.sha256(
        json.dumps(body, sort_keys=True, ensure_ascii=False).encode()).hexdigest()
    body["serialNumber"] = "urn:uuid:" + str(uuid.UUID(digest[:32]))
    return body


def main() -> int:
    ap = argparse.ArgumentParser(description=__doc__)
    ap.add_argument("--check", action="store_true",
                    help="校验已提交的 agbom.json 与代码一致（NSA 工具清单钉住）")
    args = ap.parse_args()

    generated = json.dumps(build_agbom(), indent=2, ensure_ascii=False,
                           sort_keys=True) + "\n"
    if args.check:
        if not OUT.exists():
            print(f"MISSING: {OUT}")
            return 1
        if OUT.read_text(encoding="utf-8") != generated:
            print("DRIFT: agbom.json 与当前工具定义不一致——工具被改动过，"
                  "请确认改动是预期的并重新生成")
            return 1
        print(f"OK: {OUT.name} 一致（{len(build_agbom()['tools'])} tools，零漂移）")
        return 0
    OUT.write_text(generated, encoding="utf-8")
    print(f"WROTE: {OUT}（{len(build_agbom()['tools'])} tools）")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
