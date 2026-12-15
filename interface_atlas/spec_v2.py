"""剂量报告规范 v2.0：标准对齐层（ITRUSST / WALT / RATES / 电荷安全）.

设计原则
--------
1. **不改变 v1**：`dosimetry.DOSE_SPEC` 与四层评分保持冻结，v2 只新增字段与
   标准映射；因此既有 48 条 L1 条文、103 条证据与 214 项测试零破坏。
2. **对齐而非另起**：每个新增字段都挂到一份公开标准（ITRUSST TUS 报告、
   WALT PBM 报告建议、Shannon 电荷安全、VNS 实践共识），并写明"为什么必要"。
3. **可执行**：`validate()` 输出缺失字段、按标准分组的缺口、v1/v2 双覆盖率；
   `schema()` 导出 draft 2020-12 JSON Schema，供期刊/设备厂/agent 直接校验。
4. **诚实边界**：没有正式共识的领域（VNS 剂量、机械加载）明确标注为
   "项目草案 + 行业实践"，不冒充国际标准。

v2 不是"更严格的评分"，而是"更完整的报告契约"：v1 回答"四层剂量是否报全"，
v2 回答"是否达到 2024–2026 年公开报告标准的最低可复现要求"。
"""
from __future__ import annotations

import json
from typing import Iterable

from . import dosimetry

DISCLAIMER = (
    "剂量报告规范 v2（社区草案 + 公开标准映射），非监管标准、非临床处方；"
    "字段齐全不等于疗效成立，缺失字段不等于研究无效。"
)

# ---------------------------------------------------------------------------
# 公开标准注册表（版本与范围写死，便于引用与审计）
# ---------------------------------------------------------------------------
STANDARDS: dict[str, dict] = {
    "ITRUSST-TUS-2024": {
        "name": "ITRUSST consensus on standardised reporting for transcranial ultrasound stimulation",
        "year": 2024,
        "scope": "经颅超声刺激的报告要素：换能器、驱动、自由场、脉冲时序、in situ 估计、安全参数",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC12436198/",
        "status": "published-consensus",
    },
    "ITRUSST-SAFETY-2025": {
        "name": "ITRUSST consensus on biophysical safety for transcranial ultrasound stimulation",
        "year": 2025,
        "scope": "热指数、机械指数、非显著风险阈值与安全报告",
        "url": "https://pmc.ncbi.nlm.nih.gov/articles/PMC12644226/",
        "status": "published-consensus",
    },
    "WALT-PBM-2026": {
        "name": "WALT position / PBM reporting recommendations",
        "year": 2026,
        "scope": "波长、功率（实测）、辐照度、能量密度、光斑、距离、频率、疗程、累计能量",
        "url": "https://doi.org/10.3390/jcm15031304",
        "status": "published-position",
    },
    "RATES-2025": {
        "name": "Report Approval for Transcranial Electrical Stimulation (RATES)",
        "year": 2025,
        "scope": "tES 报告清单（66 项，26 项核心）；本项目用于电场模态的字段设计参照",
        "url": "https://doi.org/10.1038/s41596-025-01259-0",
        "status": "published-consensus",
    },
    "SHANNON-1992": {
        "name": "Shannon, A model of safe levels for electrical stimulation",
        "year": 1992,
        "scope": "电荷/电荷密度安全边界 log10(D)=k−log10(Q)，k=1.5 保守、k=1.7 常用",
        "url": "https://doi.org/10.1109/10.126616",
        "status": "peer-reviewed",
    },
    "VNS-PRACTICE": {
        "name": "VNS 剂量实践共识（项目汇编；无单一正式标准）",
        "year": 2026,
        "scope": "电荷、电荷密度、极性、占空比、ECAP 定义、纤维选择性",
        "url": "https://github.com/lm203688/interface-atlas/blob/main/DOSE_REPORTING_SPEC.md",
        "status": "project-draft",
    },
    "MECH-PRACTICE": {
        "name": "机械加载报告实践（项目汇编）",
        "year": 2026,
        "scope": "循环数、间歇、预适应、应变率、各向异性",
        "url": "https://github.com/lm203688/interface-atlas/blob/main/DOSE_REPORTING_SPEC.md",
        "status": "project-draft",
    },
    "METAB-PRACTICE": {
        "name": "代谢/微生物暴露报告实践（项目汇编）",
        "year": 2026,
        "scope": "批次身份、生物利用度",
        "url": "https://github.com/lm203688/interface-atlas/blob/main/DOSE_REPORTING_SPEC.md",
        "status": "project-draft",
    },
}


def _f(key: str, label: str, tier: int, unit: str, *aliases: str, note: str = "") -> dosimetry.DoseField:
    return dosimetry.DoseField(key, label, tier, unit, aliases, note)


# ---------------------------------------------------------------------------
# v2 新增字段：只放 v1 没有的字段；alias 兼容常见英文写法
# ---------------------------------------------------------------------------
V2_FIELDS: dict[str, tuple[dosimetry.DoseField, ...]] = {
    "photobiomodulation": (
        _f("pulse_width", "脉冲宽度", 1, "us", "pulse_duration", "脉宽",
           note="连续波填 CW；脉冲波必须报脉宽"),
        _f("duty_cycle", "占空比", 1, "%", "duty", "占空比"),
        _f("treatment_frequency", "治疗频率", 1, "sessions/week", "frequency_per_week", "次/周"),
        _f("sessions_total", "总疗程次数", 1, "count", "total_sessions", "疗程", "总次数"),
        _f("cumulative_fluence", "累计能量密度", 1, "J/cm2", "cumulative_dose", "累计剂量"),
        _f("light_source_type", "光源类型", 1, "enum:laser|led|other", "source_type", "光源"),
        _f("spectral_bandwidth", "光谱带宽", 1, "nm", "bandwidth", "FWHM", "带宽"),
        _f("measured_power", "功率计实测输出功率", 2, "W", "output_power", "实测功率",
           note="设备设定值 ≠ 实测值；无功率计读数时不得称绝对剂量"),
        _f("point_count", "照射点数/部位数", 2, "count", "number_of_points", "点数"),
        _f("treatment_area", "治疗总面积", 2, "cm2", "total_area", "治疗面积"),
    ),
    "focused ultrasound": (
        _f("free_field_pressure", "自由场声压", 2, "MPa", "free_field_peak_pressure"),
        _f("focal_dimensions", "焦域尺寸（−3/−6 dB）", 2, "mm", "focal_size", "焦域"),
        _f("coupling", "耦合方式", 2, "enum:hydrogel|gel|water|other", "coupling_method", "耦合"),
        _f("driver_system", "驱动系统", 2, "text", "driver", "放大器"),
        _f("derating_method", "去额定方法", 2, "text", "derating", "衰减校正"),
        _f("pulse_repetition_frequency", "脉冲重复频率", 2, "Hz", "prf", "PRF"),
        _f("in_situ_pressure", "in situ 靶区声压", 3, "MPa", "in_situ", "原位声压"),
        _f("thermal_index", "热指数", 3, "index", "TI", "热指数"),
    ),
    "vagus nerve stimulation": (
        _f("charge_per_phase", "每相电荷", 1, "uC", "charge", "电荷量"),
        _f("charge_density", "电荷密度", 1, "uC/cm2", "charge_density_per_phase", "电荷密度"),
        _f("pulse_polarity", "脉冲极性", 1, "enum:cathodic|anodic|biphasic", "polarity", "极性"),
        _f("duty_cycle", "占空比/循环占空", 1, "%", "duty", "占空比"),
        _f("electrode_area", "电极触点面积", 2, "cm2", "contact_area", "触点面积"),
        _f("stimulation_paradigm", "刺激范式", 2, "enum:continuous|cyclic|closed_loop", "paradigm", "闭环"),
        _f("ecap_definition", "ECAP 归一化定义", 2, "text", "ecap", "ECAP 定义"),
        _f("fiber_selectivity", "纤维选择性报告", 3, "text", "selectivity", "纤维选择性"),
    ),
    "mechanical loading": (
        _f("cycles_total", "总循环数", 1, "count", "total_cycles", "循环数"),
        _f("rest_interval", "间歇时间", 1, "s", "rest", "间歇"),
        _f("preconditioning", "预适应方案", 2, "text", "preconditioning_protocol", "预适应"),
        _f("target_strain_rate", "靶区应变率", 3, "%/s", "strain_rate", "应变率"),
        _f("anisotropy", "各向异性/纤维方向", 3, "text", "fiber_orientation", "各向异性"),
    ),
    "metabolic / microbiota": (
        _f("batch_identity", "批次/菌株身份", 2, "text", "batch", "批次"),
        _f("bioavailability", "生物利用度", 3, "%", "bioavailability_pct", "生物利用度"),
    ),
}

# ---------------------------------------------------------------------------
# 字段 → 标准映射。为什么必要：直接引用标准范围，而不是自说自话。
# ---------------------------------------------------------------------------
STANDARD_MAP: dict[str, tuple[str, ...]] = {
    # PBM
    "pulse_width": ("WALT-PBM-2026",),
    "duty_cycle": ("WALT-PBM-2026", "ITRUSST-SAFETY-2025"),
    "treatment_frequency": ("WALT-PBM-2026",),
    "sessions_total": ("WALT-PBM-2026",),
    "cumulative_fluence": ("WALT-PBM-2026",),
    "light_source_type": ("WALT-PBM-2026",),
    "spectral_bandwidth": ("WALT-PBM-2026",),
    "measured_power": ("WALT-PBM-2026",),
    "point_count": ("WALT-PBM-2026",),
    "treatment_area": ("WALT-PBM-2026",),
    # v1 PBM 字段也标注标准出处（供 schema / 审计解释）
    "wavelength": ("WALT-PBM-2026",),
    "power_density": ("WALT-PBM-2026",),
    "fluence": ("WALT-PBM-2026",),
    "exposure_time": ("WALT-PBM-2026",),
    "spot_area": ("WALT-PBM-2026",),
    "applicator_distance": ("WALT-PBM-2026",),
    # US
    "free_field_pressure": ("ITRUSST-TUS-2024",),
    "focal_dimensions": ("ITRUSST-TUS-2024",),
    "coupling": ("ITRUSST-TUS-2024",),
    "driver_system": ("ITRUSST-TUS-2024",),
    "derating_method": ("ITRUSST-TUS-2024",),
    "pulse_repetition_frequency": ("ITRUSST-TUS-2024",),
    "in_situ_pressure": ("ITRUSST-TUS-2024",),
    "thermal_index": ("ITRUSST-SAFETY-2025", "ITRUSST-TUS-2024"),
    "mechanical_index": ("ITRUSST-SAFETY-2025", "ITRUSST-TUS-2024"),
    "temperature_rise": ("ITRUSST-SAFETY-2025",),
    "skull_attenuation": ("ITRUSST-TUS-2024",),
    # VNS
    "charge_per_phase": ("SHANNON-1992", "VNS-PRACTICE"),
    "charge_density": ("SHANNON-1992", "VNS-PRACTICE"),
    "pulse_polarity": ("VNS-PRACTICE",),
    "electrode_area": ("VNS-PRACTICE", "SHANNON-1992"),
    "stimulation_paradigm": ("VNS-PRACTICE",),
    "ecap_definition": ("VNS-PRACTICE",),
    "fiber_selectivity": ("VNS-PRACTICE",),
    "neural_dose": ("VNS-PRACTICE",),
    # 机械 / 代谢
    "cycles_total": ("MECH-PRACTICE",),
    "rest_interval": ("MECH-PRACTICE",),
    "preconditioning": ("MECH-PRACTICE",),
    "target_strain_rate": ("MECH-PRACTICE",),
    "anisotropy": ("MECH-PRACTICE",),
    "batch_identity": ("METAB-PRACTICE",),
    "bioavailability": ("METAB-PRACTICE",),
}

# 未列入 STANDARD_MAP 的 v1 字段：归入项目自身的四层本体，不冒充外部标准。
LOCAL_FIELDS = {
    "applicator_angle", "beam_profile", "target_fluence", "target_depth",
    "tissue_optics", "anatomy_source", "frequency", "current", "session_duration",
    "site", "electrode_geometry", "fascicle_target", "impedance",
    "target_organ_engagement", "intensity", "pulse_duration", "transducer_geometry",
    "target_pressure", "target_temperature", "tissue_acoustics", "strain_or_shear",
    "substrate_stiffness", "loading_waveform", "contact_geometry", "target_strain",
    "tissue_viscoelasticity", "exposure_amount", "exposure_duration",
    "compound_identity", "target_concentration",
}

_RELATIVE_WORDS = ("low", "high", "relative", "some", "若干", "一定", "lower", "higher",
                   "适量", "低剂量", "高剂量")


def fields_for(modality: str) -> tuple[dosimetry.DoseField, ...]:
    """v1 + v2 的完整字段集（v2 在前，便于阅读新增项）。"""
    m = dosimetry.canonical_modality(modality)
    return tuple(V2_FIELDS.get(m, ())) + tuple(dosimetry.DOSE_SPEC.get(m, ()))


def _lower_map(report: dict) -> dict[str, str]:
    out: dict[str, str] = {}
    for k, v in report.items():
        if v is None:
            continue
        out[str(k).strip().lower()] = str(v).strip()
    return out


def _value_for(report: dict, key: str, aliases: Iterable[str]) -> str:
    low = _lower_map(report)
    for candidate in (key, *aliases):
        v = low.get(candidate.lower(), "")
        if v:
            return v
    return ""


def _status(value: str, field: dosimetry.DoseField) -> str:
    if not value:
        return "MISSING"
    low = value.lower()
    if any(w in low for w in _RELATIVE_WORDS) and not any(c.isdigit() for c in value):
        return "RELATIVE"
    unit = field.unit
    # 文本/枚举/计数/指数类字段不要求数值后跟单位
    if unit.startswith("enum:") or unit in {"text", "count", "index"}:
        return "PRESENT"
    if any(c.isdigit() for c in value):
        unit_ok = any(u and u in value for u in unit.split("|"))
        if not unit_ok:
            return "NO_UNIT"
    return "PRESENT"


def validate(report: dict, *, source_id: str = "") -> dict:
    """校验一份报告是否满足 v2 标准对齐要求。

    返回：
      modality / v1_audit（四层完整性）/ v2_coverage / combined_coverage
      fields（逐字段状态）/ missing_v2 / incomplete_v2
      missing_by_standard / standards / notes / disclaimer
    """
    if not isinstance(report, dict):
        raise ValueError("report 必须为对象")
    modality = dosimetry.canonical_modality(report.get("modality", ""))
    if modality not in dosimetry.DOSE_SPEC:
        return {
            "source_id": source_id or str(report.get("id", "")),
            "modality": modality,
            "ok": False,
            "error": f"未知模态 {modality!r}；支持：{', '.join(dosimetry.DOSE_SPEC)}",
            "disclaimer": DISCLAIMER,
        }

    v1 = dosimetry.audit(report, source_id=source_id)
    v2_spec = V2_FIELDS.get(modality, ())
    checks: list[dict] = []
    missing_v2: list[str] = []
    incomplete_v2: list[str] = []
    by_standard: dict[str, list[str]] = {}
    for f in v2_spec:
        value = _value_for(report, f.key, f.aliases)
        st = _status(value, f) if value else "MISSING"
        stds = list(STANDARD_MAP.get(f.key, ()))
        checks.append({
            "key": f.key, "label": f.label, "tier": f.tier, "unit": f.unit,
            "status": st, "value": value, "standards": stds,
            "why": _why(f, stds),
        })
        if st == "MISSING":
            missing_v2.append(f.key)
        if st != "PRESENT":
            incomplete_v2.append(f.key)
            for s in stds:
                by_standard.setdefault(s, []).append(f.key)

    total = len(v2_spec)
    present = sum(1 for c in checks if c["status"] == "PRESENT")
    v2_cov = (present / total) if total else 1.0
    combined = 0.5 * v1.completeness_score + 0.5 * v2_cov
    return {
        "source_id": source_id or str(report.get("id", "")),
        "modality": modality,
        "ok": len(incomplete_v2) == 0,
        "v1_audit": json.loads(dosimetry.to_json(v1)),
        "v2_coverage": round(v2_cov, 3),
        "v2_present": present,
        "v2_total": total,
        "combined_coverage": round(combined, 3),
        "fields": checks,
        "missing_v2": missing_v2,
        "incomplete_v2": incomplete_v2,
        "missing_by_standard": {k: sorted(v) for k, v in sorted(by_standard.items())},
        "standards": STANDARDS,
        "notes": [
            "v1 评分与 L1 条文保持冻结；v2 字段单独计覆盖率，不改变历史判定。",
            "缺失字段的含义是『报告不足』，不是『干预无效』。",
            "标为 project-draft 的标准（VNS/机械/代谢）没有单一国际共识，引用时须注明。",
        ],
        "disclaimer": DISCLAIMER,
    }


def _why(field: dosimetry.DoseField, standards: list[str]) -> str:
    if not standards:
        return "项目四层剂量本体要求"
    names = "；".join(STANDARDS[s]["name"] for s in standards if s in STANDARDS)
    return f"报告该字段才能满足：{names}"


def schema() -> dict:
    """导出 v2 JSON Schema（draft 2020-12），合并 v1 字段。"""
    base = dosimetry.json_schema()
    props: dict = dict(base["properties"])
    for spec in V2_FIELDS.values():
        for f in spec:
            if f.key in props:
                continue
            entry: dict = {
                "type": "string",
                "description": f"{f.label}（T{f.tier}，单位 {f.unit}；标准 "
                               + ", ".join(STANDARD_MAP.get(f.key, ("LOCAL",))) + "）",
            }
            if f.unit.startswith("enum:"):
                entry["enum"] = [x.strip() for x in f.unit.split("enum:", 1)[1].split("|")]
            props[f.key] = entry

    all_map: dict[str, list[str]] = {}
    for key, stds in STANDARD_MAP.items():
        all_map[key] = list(stds)
    for key in LOCAL_FIELDS:
        all_map.setdefault(key, ["LOCAL"])

    return {
        "$schema": "https://json-schema.org/draft/2020-12/schema",
        "$id": "https://github.com/lm203688/interface-atlas/blob/main/schema/dose_report_v2.schema.json",
        "title": "Physical Intervention Dose Report Spec v2.0 (standard-aligned)",
        "description": (
            "物理干预剂量报告规范 v2（社区草案）：v1 四层剂量本体 + ITRUSST/WALT/Shannon "
            "字段映射。缺失字段表示报告不足，不表示疗效无效。"
        ),
        "type": "object",
        "required": ["id", "modality"],
        "properties": props,
        "x-tier-weights": {str(k): v for k, v in base["x-tier-weights"].items()},
        "x-standard-map": all_map,
        "x-standard-versions": STANDARDS,
        "x-disclaimer": DISCLAIMER,
    }


def render(result: dict) -> str:
    """人类可读的 v2 校验结果。"""
    if not result.get("ok", True) and "error" in result:
        return f"v2 校验失败：{result['error']}"
    lines = [
        f"剂量报告 v2 校验：{result.get('source_id') or '(未命名)'}  模态={result.get('modality')}",
        f"v1 四层完整性：{result['v1_audit']['completeness_score']:.3f}  "
        f"可复现性：{result['v1_audit']['reproducibility']}",
        f"v2 标准对齐：{result.get('v2_present')}/{result.get('v2_total')} "
        f"（{result.get('v2_coverage'):.1%}）  综合覆盖率：{result.get('combined_coverage'):.3f}",
    ]
    for std, keys in (result.get("missing_by_standard") or {}).items():
        name = STANDARDS.get(std, {}).get("name", std)
        lines.append(f"  [{std}] {name} 缺：{', '.join(keys)}")
    if not result.get("missing_by_standard"):
        lines.append("  按公开标准检查：无缺失")
    lines += ["", "字段明细："]
    for c in result.get("fields", []):
        mark = {"PRESENT": "✓", "NO_UNIT": "△", "RELATIVE": "≈", "MISSING": "✗"}[c["status"]]
        lines.append(f"  {mark} T{c['tier']} {c['key']:<24} {c['value'] or '—'}")
    lines += ["", result.get("disclaimer", DISCLAIMER)]
    return "\n".join(lines)
