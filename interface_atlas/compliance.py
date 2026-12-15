"""EU AI Act 合规证据包（可执行版）。

COMPLIANCE.md 是给人读的；本模块是同一份映射的**机器可核查版本**：
articles 是静态映射（设计 → 义务），checks 是可执行自检——每条 check 真正去
验证代码行为（响应是否带 meta、工具描述是否有边界声明、schema 是否闭合），
而不是复述文档里的承诺。任何一条 check 失败，证据包如实报告 fail。

定位（与 COMPLIANCE.md §4 一致）：工程自查，不构成法律意见；
正式合规结论须由法务复核 EUR-Lex 原文。
"""
from __future__ import annotations

import json
import re
from pathlib import Path

from . import service

REPO_ROOT = Path(__file__).resolve().parents[1]

REGULATION = "Regulation (EU) 2024/1689（EU AI Act），经 (EU) 2026/1744 修订"
DISCLAIMER = (
    "工程自查证据包，不构成法律意见，也不声称『符合 EU AI Act』；"
    "正式合规结论须由法务复核 EUR-Lex 原文。"
)

# 静态映射：与 COMPLIANCE.md §2 逐行对应。改动代码语义时必须同步改这里，
# 否则 articles 会撒谎——这正是把它放进代码（而不是只放文档）的原因。
ARTICLES = [
    {
        "article": "Art.50",
        "title": "AI 生成内容可识别、可追溯",
        "in_force_since": "2026-08-02",
        "implementation": "每个服务响应强制带 meta（library/version/evidence_fingerprint/"
                          "evidence_count/boundary），判定结果永远带来源指纹",
        "evidence": ["interface_atlas/service.py: meta(), _wrap()",
                     "tests/test_service.py"],
    },
    {
        "article": "Art.50",
        "title": "不冒充人类/权威结论",
        "in_force_since": "2026-08-02",
        "implementation": "BOUNDARY 常量写明『非临床处方、非监管结论、不构成医疗建议』，"
                          "三入口输出一致",
        "evidence": ["interface_atlas/service.py: BOUNDARY"],
    },
    {
        "article": "Art.50",
        "title": "引用可查",
        "in_force_since": "2026-08-02",
        "implementation": "每条判定带命中证据 ID；证据库 103 条均有 DOI 且经 "
                          "CrossRef/NCBI 核验；证据指纹可用于版本比对",
        "evidence": ["interface_atlas/evidence.py", "data/evidence_matrix.csv"],
    },
    {
        "article": "Art.4",
        "title": "使用者理解能力边界",
        "in_force_since": "2025-02-02",
        "implementation": "每条判定附推翻条件（什么情况下不该信）；"
                          "把『素养』工程化，比免责声明强",
        "evidence": ["interface_atlas/claimcheck.py", "L3_BENCHMARK.md"],
    },
    {
        "article": "Art.4",
        "title": "Agent 使用者同样被覆盖",
        "in_force_since": "2025-02-02",
        "implementation": "MCP 全部工具的 description 写明适用域与能力边界；"
                          "输出 structuredContent 同源带指纹",
        "evidence": ["interface_atlas/mcp_server.py: _TOOLS",
                     "MCP_SECURITY_REVIEW.md §2"],
    },
    {
        "article": "Art.5",
        "title": "不做禁止性用途",
        "in_force_since": "2025-02-02",
        "implementation": "伦理红线：不得用于健康个体增强声明、不得规避医疗监管；"
                          "参数越界只报 OUT_OF_WINDOW，不提供绕过建议",
        "evidence": ["interface_atlas/paramcheck.py", "SECURITY.md"],
    },
    {
        "article": "Annex III / I",
        "title": "高风险分类规避（当前定位）",
        "in_force_since": "2027-12-02 / 2028-08-02（经 2026/1744 推迟）",
        "implementation": "定位为科研证据审计与降阶剂量代理，不输出诊断/处方，"
                          "不接入治疗决策回路；Annex 适用性须由法务判断",
        "evidence": ["interface_atlas/service.py: BOUNDARY", "PRODUCT_V2.md §7"],
    },
]

# 工具描述必须出现的边界语言（任一命中即算有边界声明）。
_BOUNDARY_MARKERS = (
    "不可用于临床决策", "非监管", "非临床", "非医疗建议", "不构成医疗建议",
    "不替代", "非疗效", "不可直接推断疗效", "非真实患者影像", "非经验值",
    "只读", "非合规认证",
)


def _sha256(obj) -> str:
    import hashlib
    blob = json.dumps(obj, sort_keys=True, ensure_ascii=False,
                      separators=(",", ":")).encode("utf-8")
    return hashlib.sha256(blob).hexdigest()


def _check_meta_complete() -> dict:
    """Art.50 可执行核验：每个响应必须带完整 meta。"""
    m = service.meta()
    required = ["library", "version", "evidence_fingerprint",
                "evidence_count", "boundary"]
    missing = [k for k in required if not m.get(k)]
    return {
        "id": "response-meta-complete",
        "article": "Art.50",
        "status": "pass" if not missing else "fail",
        "detail": "meta 五要素齐全" if not missing else f"缺少 {missing}",
    }


def _check_boundary_declared() -> dict:
    ok = "不构成医疗建议" in service.BOUNDARY and "非监管结论" in service.BOUNDARY
    return {
        "id": "boundary-declared",
        "article": "Art.50",
        "status": "pass" if ok else "fail",
        "detail": service.BOUNDARY if ok else "BOUNDARY 缺少关键边界措辞",
    }


def _check_evidence_fingerprint() -> dict:
    m = service.meta()
    fp = m["evidence_fingerprint"]
    ok = bool(re.fullmatch(r"[0-9a-f]{12}", fp)) and m["evidence_count"] >= 103
    return {
        "id": "evidence-fingerprint-live",
        "article": "Art.50",
        "status": "pass" if ok else "fail",
        "detail": f"fingerprint={fp}，evidence_count={m['evidence_count']}（≥103）",
    }


def _check_schemas_closed() -> dict:
    from . import mcp_server
    open_tools = [t["name"] for t in mcp_server._TOOLS
                  if t["inputSchema"].get("additionalProperties") is not False]
    return {
        "id": "mcp-schemas-closed",
        "article": "Art.4",
        "status": "pass" if not open_tools else "fail",
        "detail": (f"{len(mcp_server._TOOLS)} 个 inputSchema 全部 "
                   "additionalProperties: false") if not open_tools
                  else f"未闭合：{open_tools}",
    }


def _check_descriptions_bounded() -> dict:
    from . import mcp_server
    unbounded = [t["name"] for t in mcp_server._TOOLS
                 if not any(mk in t["description"] for mk in _BOUNDARY_MARKERS)]
    return {
        "id": "mcp-descriptions-bounded",
        "article": "Art.4",
        "status": "pass" if not unbounded else "fail",
        "detail": (f"{len(mcp_server._TOOLS)} 个工具描述全部含边界声明")
                  if not unbounded else f"缺少边界声明：{unbounded}",
    }


def _check_inventory_pinned() -> dict:
    """NSA 指南第 2 条（工具清单钉住）：仓库内 agbom.json 与当前工具逐指纹一致。"""
    from . import mcp_server
    path = REPO_ROOT / "agbom.json"
    if not path.exists():
        return {
            "id": "mcp-tool-inventory-pinned",
            "article": "Art.4",
            "status": "skip",
            "detail": "agbom.json 不在当前环境（wheel 安装不含仓库根文件）；"
                      "源码部署下本项为 pass/fail",
        }
    committed = {t["name"]: t for t in json.loads(
        path.read_text(encoding="utf-8"))["tools"]}
    live = {t["name"]: {
        "description_sha256": _sha256(t["description"]),
        "inputSchema_sha256": _sha256(t["inputSchema"]),
    } for t in mcp_server._TOOLS}
    drift = sorted(
        set(committed) ^ set(live)
        or [n for n in committed
            if committed[n]["description_sha256"] != live[n]["description_sha256"]
            or committed[n]["inputSchema_sha256"] != live[n]["inputSchema_sha256"]]
    )
    return {
        "id": "mcp-tool-inventory-pinned",
        "article": "Art.4",
        "status": "pass" if not drift else "fail",
        "detail": (f"{len(live)} 个工具定义与 agbom.json 指纹一致（零漂移）")
                  if not drift else f"工具定义漂移：{drift}；请重新生成 agbom.json",
    }


def _check_sbom_consistent() -> dict:
    path = REPO_ROOT / "sbom.json"
    if not path.exists():
        return {
            "id": "sbom-version-consistent",
            "article": "Art.50",
            "status": "skip",
            "detail": "sbom.json 不在当前环境（wheel 安装不含仓库根文件）",
        }
    doc = json.loads(path.read_text(encoding="utf-8"))
    v = doc["metadata"]["component"]["version"]
    ok = v == service.meta()["version"]
    return {
        "id": "sbom-version-consistent",
        "article": "Art.50",
        "status": "pass" if ok else "fail",
        "detail": (f"sbom.json 版本 {v} 与库版本一致")
                  if ok else f"sbom.json 版本 {v} ≠ 库版本 {service.meta()['version']}",
    }


def run_checks() -> list[dict]:
    return [
        _check_meta_complete(),
        _check_boundary_declared(),
        _check_evidence_fingerprint(),
        _check_schemas_closed(),
        _check_descriptions_bounded(),
        _check_inventory_pinned(),
        _check_sbom_consistent(),
    ]


def pack() -> dict:
    """生成合规证据包（与三入口响应同构：meta + result）。"""
    checks = run_checks()
    result = {
        "regulation": REGULATION,
        "scope": "当前已生效义务的工程自查：Art.4 素养 / Art.5 禁令 / Art.50 透明度",
        "disclaimer": DISCLAIMER,
        "articles": ARTICLES,
        "checks": checks,
        "all_passed": all(c["status"] in ("pass", "skip") for c in checks),
        "failed": [c["id"] for c in checks if c["status"] == "fail"],
    }
    return service._wrap(result)
