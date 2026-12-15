"""产品化服务层：CLI / Web API / MCP 三个入口共享的同一内核.

设计原则（继承项目质量门禁）：
  1. 本模块只做"搬运与呈现" —— 所有判定逻辑仍在 claimcheck/paramcheck/dosimetry 等内核模块；
  2. 每个响应都带证据指纹、库版本与边界声明，可被外部审计；
  3. 所有输出 JSON 可序列化，不给不可信的跨进程对象。
"""
from __future__ import annotations

import json
import math

from . import __version__, anatomy, claimcheck, dosimetry, evidence, l3bench, paramcheck
from . import light_field, ultrasound_field as usfield, electric_field as esfield
from . import absolute_dose as absdose, dose_card as dosecard, exposure, proof, spec_v2, vns

BOUNDARY = (
    "科研降阶模型与社区草案规范，非临床处方、非监管结论、不构成医疗建议；"
    "自发报告≠发生率；RNA≠膜蛋白；设备参数≠靶区剂量。"
)

# 资源耗尽防护边界：三入口（CLI/MCP/Web）共享，避免"修一个门、另两个还开着"。
# 这些是数量上限，不是语义校验——语义错误仍由内核 fail-fast。
MAX_TEXT_CHARS = 4000
MAX_EVIDENCE_LIMIT = 500
MAX_SAMPLE_N = 1000


def _bounded_text(text: str) -> str:
    if not isinstance(text, str):
        raise ValueError("宣称文本须为字符串")
    s = text.strip()
    if not s:
        raise ValueError("宣称文本不能为空")
    if len(s) > MAX_TEXT_CHARS:
        raise ValueError(f"宣称文本过长（>{MAX_TEXT_CHARS} 字符）")
    return s


def _clamp_int(value, *, lo: int, hi: int, default: int) -> int:
    try:
        v = int(value)
    except (TypeError, ValueError):
        v = default
    return max(lo, min(hi, v))


def _num(params: dict, key: str, *, default=None, lo=None, hi=None,
         required: bool = False) -> float | None:
    """从 params 取数值并做边界校验；缺失时按 required 决定报错或取默认值。"""
    if not isinstance(params, dict):
        raise ValueError("params 必须为对象")
    raw = params.get(key)
    if raw is None or raw == "":
        if required:
            raise ValueError(f"缺少必填参数 {key}")
        return default
    try:
        v = float(raw)
    except (TypeError, ValueError) as exc:
        raise ValueError(f"参数 {key} 必须为数值") from exc
    if not math.isfinite(v):
        raise ValueError(f"参数 {key} 必须为有限数")
    if lo is not None and v < lo:
        raise ValueError(f"参数 {key} 不能小于 {lo}")
    if hi is not None and v > hi:
        raise ValueError(f"参数 {key} 不能大于 {hi}")
    return v


def meta() -> dict:
    """服务元信息：版本 + 证据指纹 + 边界声明（每次响应必带）."""
    rows = evidence.load()
    return {
        "library": "interface-atlas",
        "version": __version__,
        "evidence_fingerprint": evidence.fingerprint(rows),
        "evidence_count": len(rows),
        "boundary": BOUNDARY,
    }


def _wrap(payload: dict) -> dict:
    return {"meta": meta(), "result": payload}


def claim_check(text: str) -> dict:
    """宣称 → 四级判定（SUPPORTED/REFUTED/EXCEEDED/NO_EVIDENCE）+ 推翻条件."""
    return _wrap(claimcheck.check(_bounded_text(text)))


def param_check(payload: dict, source_id: str = "") -> dict:
    """参数报告 → 五级预检（COMPLETE/PARTIAL/INSUFFICIENT/OUT_OF_WINDOW/NO_EVIDENCE）."""
    if not isinstance(payload, dict) or not payload.get("modality"):
        raise ValueError("payload 需为含 modality 字段的对象")
    rep = paramcheck.check(payload, source_id=source_id or str(payload.get("id", "")))
    return _wrap(__import__("json").loads(paramcheck.to_json(rep)))


def dose_audit(payload: dict, source_id: str = "") -> dict:
    """剂量报告 → T1–T4 完整性审计 + 可复现性四档判定."""
    if not isinstance(payload, dict) or not payload.get("modality"):
        raise ValueError("payload 需为含 modality 字段的对象")
    rep = dosimetry.audit(payload, source_id=source_id or str(payload.get("id", "")))
    return _wrap(__import__("json").loads(dosimetry.to_json(rep)))


def evidence_query(modality: str | None = None, gene: str | None = None,
                   cell_type: str | None = None, grade_min: str | None = None,
                   human_only: bool = False, keyword: str | None = None,
                   limit: int = 50) -> dict:
    """证据库查询（只读）."""
    rows = evidence.load()
    rows = evidence.query(rows, modality=modality, gene=gene, cell_type=cell_type,
                          grade_min=grade_min, human_only=human_only, keyword=keyword)
    capped = _clamp_int(limit, lo=1, hi=MAX_EVIDENCE_LIMIT, default=50)
    return _wrap({"count": len(rows), "rows": rows[:capped], "limit_applied": capped})


def dose_field(modality: str, params: dict) -> dict:
    """三模态剂量场：设备/组织参数 → 靶区剂量（降阶代理，如实标注边界）.

    modality: light | ultrasound | electric
    """
    params = dict(params or {})
    if modality == "light":
        preset = params.get("preset")
        if preset:
            if preset not in light_field.TISSUE_PRESETS:
                raise ValueError(f"未知组织预设 {preset}；可用：{', '.join(light_field.TISSUE_PRESETS)}")
            tissue = light_field.TISSUE_PRESETS[preset]
        else:
            tissue = light_field.TissueOptics(
                float(params.get("mu_a", 0.3)), float(params.get("mu_sp", 70.0)),
                float(params.get("g", 0.90)), float(params.get("n", 1.40)), "custom",
            )
        res = light_field.dose_field(
            tissue,
            depths_cm=params.get("depths_cm"),
            max_depth_cm=float(params.get("max_depth_cm", 2.0)),
            n_points=int(params.get("n_points", 41)),
            target_depth_cm=float(params.get("target_depth_cm", 0.5)),
            geometry=params.get("geometry", "plane"),
        )
        return _wrap(res.as_dict())
    if modality == "ultrasound":
        preset = params.get("preset", "tfus_transcranial")
        if preset not in usfield.TRANSDUCER_PRESETS:
            raise ValueError(f"未知换能器预设 {preset}；可用：{', '.join(usfield.TRANSDUCER_PRESETS)}")
        tr = usfield.TRANSDUCER_PRESETS[preset]
        skull_name = params.get("skull", "skull_thin")
        if skull_name not in usfield.TISSUE_PRESETS:
            raise ValueError(f"未知组织预设 {skull_name}；可用：{', '.join(usfield.TISSUE_PRESETS)}")
        layers = (usfield.TISSUE_PRESETS[skull_name],)
        res = usfield.dose_field(
            tr, layers,
            duty_cycle=float(params.get("duty_cycle", 1.0)),
            pulse_duration_s=float(params.get("pulse_duration_s", 1.0)),
        )
        return _wrap(res.as_dict())
    if modality == "electric":
        layers = esfield.UNIFORM_SPHERE if params.get("preset") == "uniform" else esfield.HEAD_4SPHERE
        res = esfield.dose_field(
            float(params.get("current_ma", 1.0)),
            layers=layers,
            target_depth_cm=float(params.get("target_depth_cm", 2.2)),
            electrode_area_cm2=float(params.get("electrode_area_cm2", 35.0)),
            n_harmonics=int(params.get("n_harmonics", 32)),
        )
        return _wrap(res.as_dict())
    if modality == "vns":
        res = vns.neural_dose(
            _num(params, "current_ma", required=True, lo=1e-9),
            _num(params, "pulse_width_us", required=True, lo=1e-9),
            electrode_area_cm2=_num(params, "electrode_area_cm2", default=0.10, lo=1e-6),
            frequency_hz=_num(params, "frequency_hz", default=20.0, lo=1e-9),
            target_recruitment=_num(params, "target_recruitment", default=0.5, lo=0.01, hi=0.99),
        )
        return _wrap(res)
    raise ValueError(f"未知模态 {modality}；可用：light / ultrasound / electric / vns")


# ---------------------------------------------------------------------------
# v2 产品层：标准对齐 / 绝对剂量 / 暴露算子 / VNS / 证明 / Dose Card
# ---------------------------------------------------------------------------

def spec_v2_validate(payload: dict, source_id: str = "") -> dict:
    """剂量报告 v2 标准对齐校验（ITRUSST / WALT / Shannon）。"""
    if not isinstance(payload, dict):
        raise ValueError("payload 必须为对象")
    if not payload.get("modality"):
        raise ValueError("payload 需含 modality 字段")
    return _wrap(spec_v2.validate(payload, source_id=source_id or str(payload.get("id", ""))))


def spec_v2_schema() -> dict:
    """导出 v2 JSON Schema（机器可读报告契约）。"""
    return _wrap({"schema": spec_v2.schema()})


def absolute_light_dose(params: dict) -> dict:
    """绝对光剂量：实测功率 + 光斑 + 深度 → J/cm³ + 95% 区间。"""
    params = dict(params or {})
    profile = params.get("depth_profile_cm")
    if profile is not None:
        if not isinstance(profile, (list, tuple)) or not profile:
            raise ValueError("depth_profile_cm 必须为非空数组")
        if len(profile) > 100:
            raise ValueError("depth_profile_cm 最多 100 个点")
        profile = tuple(float(x) for x in profile)
    res = absdose.absolute_dose(
        _num(params, "power_w", required=True, lo=1e-12),
        _num(params, "beam_area_cm2", required=True, lo=1e-12),
        _num(params, "depth_cm", required=True, lo=1e-9),
        _num(params, "exposure_time_s", required=True, lo=1e-9),
        tissue=str(params.get("tissue", "muscle_nir")),
        distance_cm=_num(params, "distance_cm", default=0.0, lo=0.0),
        divergence_half_angle_deg=_num(params, "divergence_half_angle_deg", default=0.0, lo=0.0, hi=89.9),
        geometry=str(params.get("geometry", "plane")),
        measured_power=bool(params.get("measured_power", True)),
        depth_profile_cm=profile,
    )
    return _wrap(res)


def exposure_operator(name: str, params: dict) -> dict:
    """暴露算子：物理剂量 → 细胞暴露（机制假设，非疗效）。"""
    if not isinstance(name, str) or not name:
        raise ValueError("算子名不能为空")
    return _wrap(exposure.evaluate(name, dict(params or {})))


def exposure_operators() -> dict:
    """算子目录。"""
    return _wrap({"operators": exposure.catalog()})


def vns_neural_dose(params: dict) -> dict:
    """VNS/ECAP 神经剂量：电流/脉宽/电极 → 招募 + 治疗窗 + 电荷安全。"""
    params = dict(params or {})
    dose = vns.neural_dose(
        _num(params, "current_ma", required=True, lo=1e-9),
        _num(params, "pulse_width_us", required=True, lo=1e-9),
        electrode_area_cm2=_num(params, "electrode_area_cm2", default=0.10, lo=1e-6),
        frequency_hz=_num(params, "frequency_hz", default=20.0, lo=1e-9),
        target_recruitment=_num(params, "target_recruitment", default=0.5, lo=0.01, hi=0.99),
    )
    curve = None
    if params.get("currents_ma") is not None:
        currents = params["currents_ma"]
        if not isinstance(currents, (list, tuple)) or not currents:
            raise ValueError("currents_ma 必须为非空数组")
        if len(currents) > 200:
            raise ValueError("currents_ma 最多 200 个点")
        curve = vns.ecap_curve([float(x) for x in currents], float(params["pulse_width_us"]),
                               electrode_area_cm2=float(params.get("electrode_area_cm2", 0.10)))
    return _wrap({"dose": dose, "ecap_curve": curve})


def dose_card(payload: dict) -> dict:
    """完整评估旅程 → Dose Card（JSON + Markdown），带内容哈希与签名。"""
    if not isinstance(payload, dict):
        raise ValueError("payload 必须为对象")
    text = _bounded_text(payload.get("text", ""))
    claim = claimcheck.check(text)

    audit = None
    v2 = None
    report = payload.get("report")
    if report:
        if not isinstance(report, dict) or not report.get("modality"):
            raise ValueError("report 需为含 modality 的对象")
        audit = json.loads(dosimetry.to_json(dosimetry.audit(report, source_id=str(report.get("id", "")))))
        v2 = spec_v2.validate(report, source_id=str(report.get("id", "")))

    absolute = None
    if payload.get("absolute"):
        absolute = absolute_light_dose(payload["absolute"])["result"]
    vns_result = None
    if payload.get("vns"):
        vns_result = vns_neural_dose(payload["vns"])["result"]["dose"]
    exposure_result = None
    if payload.get("exposure"):
        exp = payload["exposure"]
        if not isinstance(exp, dict) or not exp.get("operator"):
            raise ValueError("exposure 需为含 operator 的对象")
        exposure_result = exposure.evaluate(exp["operator"], dict(exp.get("params") or {}))

    card = dosecard.build(
        claim_text=text, claim_result=claim, dose_audit=audit,
        absolute=absolute, vns_result=vns_result, exposure=exposure_result,
        spec_v2=v2, generated_utc=payload.get("generated_utc"),
    )
    return _wrap({"card": card, "markdown": dosecard.to_markdown(card)})


def dose_card_html(payload: dict) -> str:
    """Dose Card 的自包含 HTML（供浏览器直接打印/分享）。"""
    card = dose_card(payload)["result"]["card"]
    return dosecard.to_html(card)


def verify_proof(payload: dict, proof_doc: dict) -> dict:
    """离线验证任意 payload + 证明体。"""
    if not isinstance(payload, dict) or not isinstance(proof_doc, dict):
        raise ValueError("payload 与 proof 均须为对象")
    return _wrap(proof.verify(payload, proof_doc))


def verify_card(card: dict) -> dict:
    """验证一张 Dose Card 的签名与内容哈希。"""
    if not isinstance(card, dict):
        raise ValueError("card 必须为对象")
    return _wrap(dosecard.verify_card(card))


def headmodel_list() -> dict:
    """内置代理体模清单（含许可门禁结论）."""
    out = []
    for name, m in anatomy.BUILTIN_MODELS.items():
        ok, reason = anatomy.check_license(m, commercial=True)
        d = m.as_dict()
        d["name"] = name
        d["commercial_ok"] = ok
        d["license_note"] = reason
        out.append(d)
    return _wrap({"models": out, "note": "内置体模为解析/统计代理，非真实患者影像；真实头模由用户接入并遵守数据许可。"})


def headmodel_sample(n: int = 100, seed: int = 20261119) -> dict:
    """群体解剖抽样（illustrative 示例分布，固定 seed 可复现）."""
    capped = _clamp_int(n, lo=1, hi=MAX_SAMPLE_N, default=100)
    models = anatomy.population_sample(n=capped, seed=int(seed))
    skulls = [m.skull_thickness_mm() for m in models]
    return _wrap({
        "n": len(models), "seed": int(seed), "limit_applied": capped,
        "skull_thickness_mm": {"min": min(skulls), "max": max(skulls),
                               "mean": sum(skulls) / len(skulls)},
        "note": "示例分布非经验值；真实群体统计用 load_population_stats() 替换。",
    })


def headmodel_license(name: str, commercial: bool = False) -> dict:
    """fail-closed 许可门禁."""
    m = anatomy.get_model(name)
    ok, reason = anatomy.check_license(m, commercial=bool(commercial))
    return _wrap({"model": name, "commercial": bool(commercial), "allowed": ok, "reason": reason})


def l3_cases() -> dict:
    """L3 基准种子案例（每条带推翻条件）."""
    return _wrap({"cases": [c.as_dict() for c in l3bench.CASES],
                  "protocol_note": "多指标协议，拒绝单一 MAE 与聚合总分；预印本/会议条目已标注。"})


def report(text: str) -> dict:
    """完整评估旅程：宣称 → 判定 → 剂量完整性 → 相关证据（一次请求跑通）."""
    s = _bounded_text(text)
    claim = claimcheck.check(s)
    matched = claim.get("matched_ids", []) + claim.get("counter_ids", [])
    rows = evidence.load()
    related = [r for r in rows if r.get("id") in matched][:10]
    return _wrap({
        "claim": s,
        "verdict": claim,
        "related_evidence": related,
        "journey": ["claim", "evidence", "dose_audit", "dose_field", "l3_bench"],
        "note": "剂量场补算与基准比对请用 dose_field / l3_cases 端点按模态细化。",
    })
