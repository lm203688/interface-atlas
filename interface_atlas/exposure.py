"""暴露算子层：从「物理剂量场」到「细胞层面暴露」的可证伪桥梁.

为什么需要这一层
----------------
物理剂量（W/cm²、MPa、V/m）本身不等于「细胞发生了什么」。但直接把剂量
说成疗效，是伪科学最常见的跳步。本模块只做**机制算子**：

    field / dose  ->  exposure(量 + 单位 + 不确定度 + 机制 + 证据 + 推翻条件)

每个算子都明确标注：
  * `hypothesis_only=True`：输出是机制假设，不是疗效预测；
  * `applicability`：只在什么条件下成立；
  * `falsifier`：什么实验能推翻它；
  * `evidence_ids`：证据库中真实存在的条目（没有就写空，并说明原因）。

五个算子
  photochemical   光化学暴露（光子吸收率、线粒体能量剂量）
  photothermal    光热暴露（温升、CEM43）
  mechanical      机械暴露（PIEZO1/TRPV4 Hill 激活概率）
  electrical      电暴露（膜极化、激活概率）
  receptor        受体占据（Hill 方程）

边界：本模块不输出「ATP 提升 X%」「炎症下降 Y%」「疗效概率」这类没有
实测支撑的结论；它输出的是可被实验检验的中间量。
"""
from __future__ import annotations

import math

DISCLAIMER = (
    "暴露算子输出的是机制假设与可检验中间量，不是疗效预测、不是临床结论；"
    "阈值与 Hill 参数来自文献近似，必须用实验标定后才能用于推断。"
)

# 物理常数
_H = 6.62607015e-34
_C = 2.99792458e8

# 真实存在的证据 ID（与 data/evidence_matrix.csv 对齐；不编造）
_EVIDENCE_PBM = ("PBM-023", "PBM-017", "PBM-019")
_EVIDENCE_MECH = ("MECH-015", "MECH-004")
_EVIDENCE_FUS = ("FUS-004", "FUS-008")

OPERATORS: dict[str, dict] = {
    "photochemical": {
        "name": "光化学暴露",
        "inputs": ["fluence_j_cm2", "wavelength_nm", "mu_a_per_cm"],
        "optional": ["exposure_time_s", "action_spectrum"],
        "output_unit": "J/cm3 (absorbed), photons/cm3/s",
        "mechanism": "光子被内源色团（细胞色素 c 氧化酶等）吸收 → 线粒体信号",
        "evidence_ids": list(_EVIDENCE_PBM),
        "applicability": "630–850 nm、非烧蚀、组织光学参数已知；不含光敏剂",
        "falsifier": "若在相同吸收能量下 COX 活性/ATP 无变化，或作用谱与预测不符，则算子失效",
        "hypothesis_only": True,
    },
    "photothermal": {
        "name": "光热暴露",
        "inputs": ["absorption_w_cm3", "exposure_time_s"],
        "optional": ["density_g_cm3", "specific_heat_j_g_k", "perfusion_factor", "baseline_c"],
        "output_unit": "degC, CEM43",
        "mechanism": "吸收能量 → 温升 → 热剂量（Arrhenius/CEM43 经验模型）",
        "evidence_ids": list(_EVIDENCE_PBM),
        "applicability": "绝热或已知灌注的一维均匀组织；不含相变/空化",
        "falsifier": "若实测温升与预测相差 >1°C 或 CEM43 与损伤不符，则需替换热模型",
        "hypothesis_only": True,
    },
    "mechanical": {
        "name": "机械暴露",
        "inputs": ["pressure_pa"],
        "optional": ["ec50_kpa", "hill_n"],
        "output_unit": "activation probability (0-1)",
        "mechanism": "机械应力 → 膜张力 → PIEZO1/TRPV4 门控（Hill 近似）",
        "evidence_ids": list(_EVIDENCE_MECH),
        "applicability": "以均匀应力近似局部膜张力；EC50 为文献量级假设",
        "falsifier": "若 PIEZO1 敲除后反应不变，或 EC50 实测偏离 >3 倍，则机制归属错误",
        "hypothesis_only": True,
    },
    "electrical": {
        "name": "电暴露",
        "inputs": ["field_v_per_m"],
        "optional": ["fiber_length_mm", "threshold_mv", "sd_rel"],
        "output_unit": "mV, activation probability",
        "mechanism": "外电场 → 轴突膜极化（激活函数近似）→ 阈值招募",
        "evidence_ids": [],
        "applicability": "准静态、单纤维集总近似；不适用于复杂折叠与各向异性组织",
        "falsifier": "若膜片钳/钙成像阈值与预测相差 >2 倍，或方向选择性不符，则算子失效",
        "hypothesis_only": True,
    },
    "receptor": {
        "name": "受体占据",
        "inputs": ["concentration", "kd"],
        "optional": ["hill_n"],
        "output_unit": "occupancy (0-1)",
        "mechanism": "配体-受体结合 → Hill 占据",
        "evidence_ids": [],
        "applicability": "平衡态、单一位点、无协同以外的复杂变构",
        "falsifier": "若结合实验测得 Kd 或 Hill 系数显著不同，则占据率失效",
        "hypothesis_only": True,
    },
}


def _positive(name: str, value) -> float:
    v = float(value)
    if not math.isfinite(v) or v <= 0:
        raise ValueError(f"{name} 必须为正的有限数")
    return v


def _round(x: float, n: int = 6) -> float:
    return round(float(x), n)


def hill(x: float, ec50: float, n: float = 1.0) -> float:
    """Hill 方程：x^n / (EC50^n + x^n)，返回 0–1。"""
    if x < 0 or ec50 <= 0 or n <= 0:
        raise ValueError("x>=0、EC50>0、n>0")
    xn = x ** n
    return xn / (ec50 ** n + xn)


def logistic(x: float, midpoint: float, scale: float) -> float:
    if scale <= 0:
        raise ValueError("scale 必须 > 0")
    z = (x - midpoint) / scale
    if z > 60:
        return 1.0
    if z < -60:
        return 1.0e-26
    return 1.0 / (1.0 + math.exp(-z))


def _cox_action_weight(wavelength_nm: float) -> float:
    """COX 作用谱近似：620/680/760/820 nm 四个峰的高斯叠加，峰值归一 1。

    这是**近似作用谱**，不是实测 action spectrum；用途是让「波长选择」可计算，
    而不是宣称某一波长疗效最强。
    """
    peaks = ((620.0, 25.0, 0.70), (680.0, 22.0, 1.00),
             (760.0, 28.0, 0.55), (820.0, 30.0, 0.85))
    w = 0.0
    for center, sigma, amp in peaks:
        w = max(w, amp * math.exp(-0.5 * ((wavelength_nm - center) / sigma) ** 2))
    return max(0.0, min(1.0, w))


def photochemical(
    fluence_j_cm2: float,
    wavelength_nm: float,
    mu_a_per_cm: float,
    *,
    exposure_time_s: float | None = None,
    action_spectrum: str = "cox-approx",
    mu_a_rel_unc: float = 0.20,
    action_rel_unc: float = 0.50,
    fluence_rel_unc: float = 0.10,
) -> dict:
    """光化学暴露：靶区吸收能量密度、光子吸收率、作用谱加权剂量。"""
    fluence = _positive("fluence_j_cm2", fluence_j_cm2)
    wavelength = _positive("wavelength_nm", wavelength_nm)
    mu_a = _positive("mu_a_per_cm", mu_a_per_cm)
    if not (380 <= wavelength <= 1100):
        raise ValueError("wavelength_nm 须在 380–1100 nm（本算子适用域）")
    if exposure_time_s is not None:
        exposure_time_s = _positive("exposure_time_s", exposure_time_s)

    absorbed = mu_a * fluence                                  # J/cm³
    photon_energy = _H * _C / (wavelength * 1e-9)              # J/photon
    photon_fluence = fluence / photon_energy                   # photons/cm²
    rate = (absorbed / photon_energy / exposure_time_s) if exposure_time_s else None  # photons/cm³/s
    weight = 1.0 if action_spectrum == "none" else _cox_action_weight(wavelength)
    effective = absorbed * weight

    unc = math.sqrt(mu_a_rel_unc ** 2 + fluence_rel_unc ** 2 +
                    (0.0 if action_spectrum == "none" else action_rel_unc ** 2))
    return {
        "operator": "photochemical",
        "wavelength_nm": wavelength,
        "absorbed_energy_density_j_cm3": _round(absorbed, 8),
        "action_spectrum": action_spectrum,
        "action_weight": _round(weight, 4),
        "effective_dose_j_cm3": _round(effective, 8),
        "photon_fluence_per_cm2": _round(photon_fluence, 3),
        "photon_absorption_rate_per_cm3_s": None if rate is None else _round(rate, 3),
        "relative_uncertainty": _round(unc, 4),
        "effective_dose_lower95_j_cm3": _round(max(0.0, effective * (1 - 1.96 * unc)), 8),
        "effective_dose_upper95_j_cm3": _round(effective * (1 + 1.96 * unc), 8),
        "mechanism": OPERATORS["photochemical"]["mechanism"],
        "evidence_ids": list(_EVIDENCE_PBM),
        "applicability": OPERATORS["photochemical"]["applicability"],
        "falsifier": OPERATORS["photochemical"]["falsifier"],
        "hypothesis_only": True,
        "notes": [
            "作用谱为近似曲线；不要用 action_weight 推断『最佳波长』。",
            "吸收能量密度 ≠ ATP 提升；下游效应必须实测。",
        ],
        "disclaimer": DISCLAIMER,
    }


def photothermal(
    absorption_w_cm3: float,
    exposure_time_s: float,
    *,
    density_g_cm3: float = 1.0,
    specific_heat_j_g_k: float = 3.6,
    perfusion_factor: float = 1.0,
    baseline_c: float = 37.0,
) -> dict:
    """光热暴露：绝热温升与 CEM43 热剂量（perfusion_factor<1 表示散热）。"""
    q = _positive("absorption_w_cm3", absorption_w_cm3) * _positive("exposure_time_s", exposure_time_s)
    rho = _positive("density_g_cm3", density_g_cm3)
    cp = _positive("specific_heat_j_g_k", specific_heat_j_g_k)
    perf = float(perfusion_factor)
    if not (0.0 < perf <= 1.0):
        raise ValueError("perfusion_factor 须在 (0, 1]")
    delta_t = q / (rho * cp) * perf
    temp = baseline_c + delta_t

    if temp >= 43.0:
        cem43 = exposure_time_s * (0.5 ** (temp - 43.0))
    elif temp >= 39.0:
        cem43 = exposure_time_s * (0.25 ** (43.0 - temp))
    else:
        cem43 = 0.0

    warnings = []
    if delta_t > 2.0:
        warnings.append("温升 >2°C：越过 ITRUSST 非显著热风险阈值，需独立热模型与实测。")
    if cem43 > 0:
        warnings.append("CEM43 > 0：已进入热剂量学讨论范围；本模型不含灌注与几何。")
    return {
        "operator": "photothermal",
        "absorbed_energy_density_j_cm3": _round(q, 8),
        "delta_t_c": _round(delta_t, 4),
        "temperature_c": _round(temp, 3),
        "cem43_min": _round(cem43 / 60.0, 4),
        "perfusion_factor": perf,
        "mechanism": OPERATORS["photothermal"]["mechanism"],
        "evidence_ids": list(_EVIDENCE_PBM),
        "applicability": OPERATORS["photothermal"]["applicability"],
        "falsifier": OPERATORS["photothermal"]["falsifier"],
        "warnings": warnings,
        "hypothesis_only": True,
        "disclaimer": DISCLAIMER,
    }


def mechanical(
    pressure_pa: float,
    *,
    ec50_kpa: float = 2.5,
    hill_n: float = 2.0,
) -> dict:
    """机械暴露：PIEZO1/TRPV4 激活概率（Hill 近似，EC50 为假设值）。"""
    p_kpa = _positive("pressure_pa", pressure_pa) / 1000.0
    ec50 = _positive("ec50_kpa", ec50_kpa)
    n = _positive("hill_n", hill_n)
    act = hill(p_kpa, ec50, n)
    return {
        "operator": "mechanical",
        "stimulus_kpa": _round(p_kpa, 6),
        "ec50_kpa": ec50,
        "hill_n": n,
        "activation_probability": _round(act, 6),
        "mechanism": OPERATORS["mechanical"]["mechanism"],
        "evidence_ids": list(_EVIDENCE_MECH),
        "applicability": OPERATORS["mechanical"]["applicability"],
        "falsifier": OPERATORS["mechanical"]["falsifier"],
        "hypothesis_only": True,
        "notes": ["EC50 为文献量级假设；必须用钙成像/膜片钳标定后才能用于推断。"],
        "disclaimer": DISCLAIMER,
    }


def electrical(
    field_v_per_m: float,
    *,
    fiber_length_mm: float = 1.0,
    threshold_mv: float = 20.0,
    sd_rel: float = 0.30,
) -> dict:
    """电暴露：轴突膜极化（1.5·E·L 集总近似）与激活概率。"""
    e = _positive("field_v_per_m", field_v_per_m)
    length_m = _positive("fiber_length_mm", fiber_length_mm) / 1000.0
    thr = _positive("threshold_mv", threshold_mv)
    sd = _positive("sd_rel", sd_rel)
    polarization_mv = 1.5 * e * length_m * 1000.0
    p = logistic(polarization_mv, thr, thr * sd)
    return {
        "operator": "electrical",
        "field_v_per_m": e,
        "fiber_length_mm": fiber_length_mm * 1.0,
        "polarization_mv": _round(polarization_mv, 6),
        "threshold_mv": thr,
        "activation_probability": _round(p, 6),
        "mechanism": OPERATORS["electrical"]["mechanism"],
        "evidence_ids": [],
        "applicability": OPERATORS["electrical"]["applicability"],
        "falsifier": OPERATORS["electrical"]["falsifier"],
        "hypothesis_only": True,
        "notes": ["1.5·E·L 为集总近似；真实激活取决于纤维几何、方向与组织电导率。"],
        "disclaimer": DISCLAIMER,
    }


def receptor(
    concentration: float,
    kd: float,
    *,
    hill_n: float = 1.0,
) -> dict:
    """受体占据：Hill 方程（浓度与 Kd 必须同单位）。"""
    c = float(concentration)
    if not math.isfinite(c) or c < 0:
        raise ValueError("concentration 必须为非负有限数")
    kd_v = _positive("kd", kd)
    n = _positive("hill_n", hill_n)
    occ = hill(c, kd_v, n)
    return {
        "operator": "receptor",
        "concentration": c,
        "kd": kd_v,
        "hill_n": n,
        "occupancy": _round(occ, 6),
        "mechanism": OPERATORS["receptor"]["mechanism"],
        "evidence_ids": [],
        "applicability": OPERATORS["receptor"]["applicability"],
        "falsifier": OPERATORS["receptor"]["falsifier"],
        "hypothesis_only": True,
        "notes": ["占据率 ≠ 通路激活 ≠ 细胞效应；需下游磷酸化/转录实测。"],
        "disclaimer": DISCLAIMER,
    }


_DISPATCH = {
    "photochemical": photochemical,
    "photothermal": photothermal,
    "mechanical": mechanical,
    "electrical": electrical,
    "receptor": receptor,
}


def evaluate(operator: str, params: dict) -> dict:
    """统一入口：按算子名分派并做参数白名单检查。"""
    if operator not in _DISPATCH:
        raise ValueError(f"未知算子 {operator!r}；可用：{', '.join(_DISPATCH)}")
    if not isinstance(params, dict):
        raise ValueError("params 必须为对象")
    fn = _DISPATCH[operator]
    allowed = set(OPERATORS[operator]["inputs"]) | set(OPERATORS[operator]["optional"])
    unknown = sorted(set(params) - allowed)
    if unknown:
        raise ValueError(f"未知参数：{', '.join(unknown)}；允许：{', '.join(sorted(allowed))}")
    missing = [k for k in OPERATORS[operator]["inputs"] if k not in params]
    if missing:
        raise ValueError(f"缺少必填参数：{', '.join(missing)}")
    return fn(**params)


def catalog() -> list[dict]:
    """算子目录（供 Web/MCP/文档展示）。"""
    return [{"operator": k, **v} for k, v in OPERATORS.items()]
