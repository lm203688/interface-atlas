"""interface-atlas MCP 服务：把判定内核以 MCP 工具形式暴露给 AI 代理.

零依赖（仅标准库），stdio 传输，newline-delimited JSON-RPC 2.0。
实现 MCP 2025-11-25 协议的 initialize / ping / tools/list / tools/call 与
notifications/initialized（静默处理）。

设计原则（继承项目质量门禁）：
  1. 与 CLI / Web API 完全同源 —— 全部调用 service.py，判定内核零分叉；
  2. 每个工具输出自带证据指纹、库版本与边界声明，代理拿到的结论可审计；
  3. 工具描述写明适用域与不可做的事（不输出疗效承诺、不越出证据库）。

启动：
    python -m interface_atlas.mcp_server
或在 MCP 客户端配置中指向该命令。
"""
from __future__ import annotations

import json
import sys
import traceback

from . import compliance, service

PROTOCOL_VERSION = "2025-11-25"

_TOOLS: list[dict] = [
    {
        "name": "claim_check",
        "description": (
            "判定一句物理干预/非药物疗法宣称是否有证据支持。返回四级判定 "
            "SUPPORTED（A/B 级人体证据支持）/ REFUTED（有人体反证）/ EXCEEDED（宣称超出实测终点）"
            "/ NO_EVIDENCE（库中无对应），每条带命中证据 ID、推翻条件与证据库指纹。"
            "适用：科研选题、营销文案审计、合规初筛。不可用于临床决策。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string", "description": "一句宣称，如『红光面板能抗衰老』"}},
            "required": ["text"],
        },
    },
    {
        "name": "paramcheck",
        "description": (
            "物理干预参数报告预检（五级判决）：参数齐 + 剂量带单位 = COMPLETE；"
            "越过公开硬安全阈值（如 tFUS MI>1.9、温升>2°C）= OUT_OF_WINDOW。"
            "本地自查线索，非监管结论。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "object", "description": "含 modality 与参数键值，如 {'modality':'photobiomodulation','wavelength':'660nm','fluence':'6J/cm2'}"},
                "source_id": {"type": "string", "description": "可选，报告标识"},
            },
            "required": ["payload"],
        },
    },
    {
        "name": "dose_audit",
        "description": (
            "按《物理干预剂量报告规范 v1》（社区草案）审计一份剂量报告的完整性："
            "四层剂量本体 T1 设备/T2 界面/T3 靶区/T4 解剖，输出 completeness_score 与"
            "可复现性四档（not_reproducible / underdetermined / reproducible_with_model /"
            " reproducible_from_report）。社区草案规范，非监管结论。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "object", "description": "含 modality 与已报字段键值"},
                "source_id": {"type": "string"},
            },
            "required": ["payload"],
        },
    },
    {
        "name": "dose_field",
        "description": (
            "L2 剂量场引擎（科研降阶代理）：给定设备/组织参数计算靶区真实剂量。"
            "light=光 P1 扩散；ultrasound=超声聚焦+颅骨衰减；electric=四层球谐电场。"
            "设备参数≠靶区剂量：同一外部参数在不同解剖下靶区可差数倍。"
            "科研降阶代理，非临床处方与监管结论。"
        ),
        "inputSchema": {
            "type": "object",
            "properties": {"modality": {"type": "string", "enum": ["light", "ultrasound", "electric", "vns"]},
                "params": {"type": "object", "description": "如 {'preset':'muscle_nir','target_depth_cm':1.0}"}},
            "required": ["modality", "params"],
        },
    },
    {
        "name": "evidence_query",
        "description": "查询物理干预证据库（103 条，A/B/C/D 分级，来源经 CrossRef/NCBI 核验）。"
                       "支持模态/基因/细胞/等级/人体证据/关键词过滤；只读，单次返回上限 500 条。"
                       "仅检索已有证据，不生成新证据、不联网补库。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "modality": {"type": "string"}, "gene": {"type": "string"},
                "cell_type": {"type": "string"}, "grade_min": {"type": "string", "enum": ["A", "B", "C", "D"]},
                "human_only": {"type": "boolean"}, "keyword": {"type": "string"},
                "limit": {"type": "integer", "default": 50},
            },
        },
    },
    {
        "name": "headmodel_list",
        "description": "列出内置解剖代理体模及许可门禁结论（fail-closed：CC BY-NC/DUA 一律拒绝商用）。"
                       "内置体模为解析/统计代理，非真实患者影像。",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "headmodel_sample",
        "description": "群体解剖抽样（固定 seed 可复现；illustrative 示例分布，非经验值、非真实患者影像），"
                       "为个体化剂量区间供数；单次 n 上限 1000。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "n": {"type": "integer", "default": 100},
                "seed": {"type": "integer", "default": 20261119},
            },
        },
    },
    {
        "name": "headmodel_license",
        "description": "按 fail-closed 许可门禁校验指定体模是否允许（商）用。"
                       "仅作工程门禁，非法律意见，不替代数据使用协议。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "name": {"type": "string"}, "commercial": {"type": "boolean", "default": False},
            },
            "required": ["name"],
        },
    },
    {
        "name": "l3_cases",
        "description": "L3 剂量-效应种子基准案例（4 个一手案例，每条带可证伪推翻条件；多指标协议，拒绝聚合总分）。"
                       "模拟剂量≠体内剂量≠效应，不可直接推断疗效。",
        "inputSchema": {"type": "object", "properties": {}},
    },
    {
        "name": "atlas_report",
        "description": "完整评估旅程：一句宣称 → 四级判定 + 相关证据（一次调用跑通『宣称→证据』链）。"
                       "仅作科研初筛，不可用于临床决策；文本上限 4000 字符。",
        "inputSchema": {
            "type": "object",
            "properties": {"text": {"type": "string"}},
            "required": ["text"],
        },
    },
    {
        "name": "spec_v2_validate",
        "description": "按剂量报告规范 v2 校验一份报告：v1 四层完整性 + v2 标准对齐"
                       "（ITRUSST 超声 / WALT 光 / Shannon 电荷），输出按标准分组的缺失字段。"
                       "社区草案，非监管结论；缺失字段表示报告不足，不表示疗效无效。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "object", "description": "含 modality 的报告字段"},
                "source_id": {"type": "string"},
            },
            "required": ["payload"],
        },
    },
    {
        "name": "absolute_dose",
        "description": "绝对光剂量：功率计实测功率 + 光斑面积 + 靶区深度 → 绝对吸收能量密度"
                       "（J/cm³）与 95% 区间（含 P1 模型系统偏差）。没有实测功率时降级为标称值；"
                       "非临床处方，未做体模标定。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "params": {"type": "object", "description": "power_w / beam_area_cm2 / depth_cm / exposure_time_s 等"},
            },
            "required": ["params"],
        },
    },
    {
        "name": "exposure_operator",
        "description": "暴露算子：物理剂量 → 细胞暴露（光化学/光热/机械/电/受体占据）。"
                       "输出为机制假设与可检验中间量，非疗效预测；阈值需实验标定。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "operator": {"type": "string", "enum": ["photochemical", "photothermal", "mechanical", "electrical", "receptor"]},
                "params": {"type": "object"},
            },
            "required": ["operator", "params"],
        },
    },
    {
        "name": "vns_neural_dose",
        "description": "VNS/ECAP 神经剂量：电流/脉宽/电极面积 → 纤维招募、归一化 ECAP、"
                       "治疗窗与 Shannon 电荷安全。纤维阈值为文献近似，绝对 ECAP 不可信；"
                       "非临床处方，不可用于临床决策。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "params": {"type": "object", "description": "current_ma / pulse_width_us / electrode_area_cm2 等"},
            },
            "required": ["params"],
        },
    },
    {
        "name": "dose_card",
        "description": "生成一页 Dose Card：宣称判定 + 证据 + 剂量 + 报告缺口 + 可验证指纹。"
                       "输出 JSON 与 Markdown；非医疗建议、非监管结论、非投资建议。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "text": {"type": "string"},
                "report": {"type": "object"},
                "absolute": {"type": "object"},
                "vns": {"type": "object"},
                "exposure": {"type": "object"},
                "generated_utc": {"type": "string"},
            },
            "required": ["text"],
        },
    },
    {
        "name": "verify_proof",
        "description": "离线验证 payload + 证明体：内容哈希与签名是否匹配。"
                       "只证明输出未被篡改，非时间戳、非法律证据；不替代第三方审计。",
        "inputSchema": {
            "type": "object",
            "properties": {
                "payload": {"type": "object"},
                "proof": {"type": "object"},
            },
            "required": ["payload", "proof"],
        },
    },
    {
        "name": "compliance_pack",
        "description": "生成 EU AI Act 合规证据包：Art.4/5/50 静态映射 + 可执行自检"
                       "（响应 meta 完整性、边界声明、schema 闭合、工具清单指纹钉住、"
                       "SBOM 版本一致）。工程自查、非合规认证，不构成法律意见；"
                       "正式结论须法务复核。",
        "inputSchema": {
            "type": "object",
            "properties": {},
        },
    },
]

# 统一拒绝未知键：声明在 schema，执行在 _validate_args（不是只写在文档里）。
for _tool in _TOOLS:
    _tool["inputSchema"]["additionalProperties"] = False

_TOOL_BY_NAME = {t["name"]: t for t in _TOOLS}


def _validate_args(name: str, arguments: object) -> str | None:
    """NSA/OWASP MCP 输入校验：拒绝未知参数与非对象入参。

    数量/长度上限在 service.py 共享内核实施，三入口一致；这里只管参数名白名单。
    """
    tool = _TOOL_BY_NAME.get(name)
    if tool is None:
        return None  # 未知工具由 _DISPATCH 分支处理，保持原有错误语义
    if not isinstance(arguments, dict):
        return "arguments 须为 JSON 对象"
    allowed = set(tool["inputSchema"].get("properties", {}))
    unknown = sorted(set(arguments) - allowed)
    if unknown:
        return f"未知参数 {', '.join(unknown)}；该工具仅接受 {', '.join(sorted(allowed)) or '（无参数）'}"
    return None


_DISPATCH = {
    "claim_check": lambda a: service.claim_check(a["text"]),
    "paramcheck": lambda a: service.param_check(a["payload"], a.get("source_id", "")),
    "dose_audit": lambda a: service.dose_audit(a["payload"], a.get("source_id", "")),
    "dose_field": lambda a: service.dose_field(a["modality"], a.get("params", {})),
    "evidence_query": lambda a: service.evidence_query(
        modality=a.get("modality"), gene=a.get("gene"), cell_type=a.get("cell_type"),
        grade_min=a.get("grade_min"), human_only=bool(a.get("human_only", False)),
        keyword=a.get("keyword"), limit=int(a.get("limit", 50))),
    "headmodel_list": lambda a: service.headmodel_list(),
    "headmodel_sample": lambda a: service.headmodel_sample(
        n=int(a.get("n", 100)), seed=int(a.get("seed", 20261119))),
    "headmodel_license": lambda a: service.headmodel_license(
        a["name"], commercial=bool(a.get("commercial", False))),
    "l3_cases": lambda a: service.l3_cases(),
    "atlas_report": lambda a: service.report(a["text"]),
    "spec_v2_validate": lambda a: service.spec_v2_validate(a["payload"], a.get("source_id", "")),
    "absolute_dose": lambda a: service.absolute_light_dose(a["params"]),
    "exposure_operator": lambda a: service.exposure_operator(a["operator"], a["params"]),
    "vns_neural_dose": lambda a: service.vns_neural_dose(a["params"]),
    "dose_card": lambda a: service.dose_card(a),
    "verify_proof": lambda a: service.verify_proof(a["payload"], a["proof"]),
    "compliance_pack": lambda a: compliance.pack(),
}


def _result(payload: dict) -> dict:
    return {
        "content": [{"type": "text", "text": json.dumps(payload, ensure_ascii=False, indent=2)}],
        "structuredContent": payload,
        "isError": False,
    }


def _error(code: int, message: str, req_id) -> dict:
    return {"jsonrpc": "2.0", "id": req_id, "error": {"code": code, "message": message}}


def handle_message(msg: dict) -> dict | None:
    """处理一条 JSON-RPC 消息；notification 返回 None."""
    method = msg.get("method", "")
    req_id = msg.get("id")
    if method.startswith("notifications/"):
        return None
    if method == "initialize":
        return {"jsonrpc": "2.0", "id": req_id, "result": {
            "protocolVersion": PROTOCOL_VERSION,
            "capabilities": {"tools": {"listChanged": False}},
            "serverInfo": {"name": "interface-atlas", "version": service.meta()["version"]},
        }}
    if method == "ping":
        return {"jsonrpc": "2.0", "id": req_id, "result": {}}
    if method == "tools/list":
        return {"jsonrpc": "2.0", "id": req_id, "result": {"tools": _TOOLS}}
    if method == "tools/call":
        params = msg.get("params", {})
        name = params.get("name", "")
        fn = _DISPATCH.get(name)
        if fn is None:
            return {"jsonrpc": "2.0", "id": req_id, "result": {
                "content": [{"type": "text",
                             "text": f"未知工具 {name}；可用：{', '.join(_DISPATCH)}"}],
                "isError": True,
            }}
        bad = _validate_args(name, params.get("arguments", {}))
        if bad:
            return {"jsonrpc": "2.0", "id": req_id, "result": {
                "content": [{"type": "text", "text": f"参数错误：{bad}"}],
                "isError": True,
            }}
        try:
            return {"jsonrpc": "2.0", "id": req_id, "result": _result(fn(params.get("arguments", {})))}
        except (ValueError, KeyError) as exc:
            return {"jsonrpc": "2.0", "id": req_id, "result": {
                "content": [{"type": "text", "text": f"参数错误：{exc}"}],
                "isError": True,
            }}
        except Exception as exc:  # 服务不得因单次调用崩溃
            traceback.print_exc(file=sys.stderr)
            return {"jsonrpc": "2.0", "id": req_id, "result": {
                "content": [{"type": "text", "text": f"内部错误：{type(exc).__name__}: {exc}"}],
                "isError": True,
            }}
    if req_id is None:
        return None
    return _error(-32601, f"未知方法 {method}", req_id)


def serve_stdio(in_stream=None, out_stream=None) -> int:
    """stdio 主循环：逐行读写 newline-delimited JSON."""
    in_stream = in_stream or sys.stdin
    out_stream = out_stream or sys.stdout
    for line in in_stream:
        line = line.strip()
        if not line:
            continue
        try:
            msg = json.loads(line)
        except json.JSONDecodeError:
            out_stream.write(json.dumps(_error(-32700, "Parse error", None)) + "\n")
            out_stream.flush()
            continue
        resp = handle_message(msg)
        if resp is not None:
            out_stream.write(json.dumps(resp, ensure_ascii=False) + "\n")
            out_stream.flush()
    return 0


def main() -> int:
    return serve_stdio()


if __name__ == "__main__":
    raise SystemExit(main())
