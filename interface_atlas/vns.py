"""VNS / ECAP 神经剂量引擎 v0：从「电流参数」到「纤维招募 + 电荷安全」.

定位
----
这是三模态之外的第四个剂量引擎：光 / 声 / 电之外，补上**神经调控剂量**。
它不预测疗效，只回答四个可审计的问题：

  1. 在给定电流、脉宽、电极面积下，各类神经纤维被招募多少？
  2. ECAP（归一化）大致多大？增长曲线的形状是否合理？
  3. 每相电荷与电荷密度是否越过 Shannon / 实践安全边界？
  4. 治疗性纤维（Aβ）与副作用纤维（Aγ/B/C）之间是否存在治疗窗？

模型
----
* 阈值-脉宽：Weiss/Lapicque 形式 `I_th(pw) = I100·(1+chronaxie/pw)/(1+chronaxie/100)`；
* 纤维异质性：对数正态阈值分布 → 平滑招募曲线；
* 电荷：`Q = I·pw`，`D = Q/A`；Shannon `log10(D)=k−log10(Q)`，k=1.5 保守；
* ECAP：大型髓鞘纤维招募的加权和（形状模型，不是绝对 µV 预测）。

诚实边界
--------
* 纤维直径/阈值/chronaxie 是**文献量级参数**，不是个体实测；
* 没有电极-神经距离、组织阻抗、纤维方向、麻醉状态；
* 绝对 ECAP 幅值不可信，只有归一化形状可用于比较；
* 不构成刺激参数处方；临床参数必须由医生与设备说明书决定。
"""
from __future__ import annotations

import math
from dataclasses import dataclass
from statistics import NormalDist

DISCLAIMER = (
    "VNS 神经剂量降阶模型：纤维阈值与 ECAP 为文献量级近似，未做个体标定；"
    "输出用于参数敏感性、假设生成与安全边界初筛，不构成临床刺激处方。"
)

_N = NormalDist()


@dataclass(frozen=True)
class FiberClass:
    key: str
    name: str
    diameter_um: float
    chronaxie_us: float
    i100_ma: float
    sigma_ln: float
    role: str

    def threshold_ma(self, pulse_width_us: float) -> float:
        if pulse_width_us <= 0:
            raise ValueError("pulse_width_us 必须 > 0")
        factor = (1.0 + self.chronaxie_us / pulse_width_us) / (1.0 + self.chronaxie_us / 100.0)
        return self.i100_ma * factor

    def recruitment(self, current_ma: float, pulse_width_us: float) -> float:
        thr = self.threshold_ma(pulse_width_us)
        z = math.log(current_ma / thr) / self.sigma_ln
        return max(0.0, min(1.0, _N.cdf(z)))

    def current_for(self, target: float, pulse_width_us: float) -> float:
        if not (0.0 < target < 1.0):
            raise ValueError("target 须在 (0,1)")
        thr = self.threshold_ma(pulse_width_us)
        return thr * math.exp(self.sigma_ln * _N.inv_cdf(target))


# 纤维类别：直径、chronaxie、100µs 阈值、阈值离散度、角色
FIBERS: tuple[FiberClass, ...] = (
    FiberClass("Aalpha", "Aα 运动纤维", 15.0, 50.0, 0.20, 0.30, "副作用：肌肉抽动"),
    FiberClass("Abeta", "Aβ 感觉传入", 9.0, 60.0, 0.25, 0.30, "治疗性：主要传入通路"),
    FiberClass("Agamma", "Aγ 运动纤维", 5.0, 80.0, 0.40, 0.35, "副作用：喉返/肌肉"),
    FiberClass("B", "B 副交感传出", 2.0, 200.0, 0.70, 0.35, "副作用：心率/支气管"),
    FiberClass("C", "C 无髓纤维", 0.8, 800.0, 2.00, 0.40, "副作用：痛觉/咳嗽"),
)
FIBER_BY_KEY = {f.key: f for f in FIBERS}

# 默认：治疗性 Aβ；副作用 Aγ/B/C（Aα 也记录但通常不作为主要窗）
THERAPEUTIC = "Abeta"
SIDE_EFFECT = ("Agamma", "B", "C")

# 电荷安全
SHANNON_K_CONSERVATIVE = 1.5
SHANNON_K_COMMON = 1.7
ADVISORY_DENSITY_UC_CM2 = 30.0   # 常见神经刺激实践参考上限（非监管阈值）


def shannon_limit_density(charge_per_phase_uc: float, k: float = SHANNON_K_CONSERVATIVE) -> float:
    """给定每相电荷，返回 Shannon 允许的最大电荷密度（µC/cm²/phase）。"""
    if charge_per_phase_uc <= 0:
        raise ValueError("charge_per_phase_uc 必须 > 0")
    return 10.0 ** (k - math.log10(charge_per_phase_uc))


def charge_safety(current_ma: float, pulse_width_us: float, electrode_area_cm2: float) -> dict:
    """每相电荷、电荷密度与 Shannon 余量。"""
    q_nc = current_ma * pulse_width_us                 # mA·µs = nC
    q_uc = q_nc / 1000.0
    density = q_uc / electrode_area_cm2
    k_actual = math.log10(q_uc) + math.log10(density) if q_uc > 0 and density > 0 else -math.inf
    limit15 = shannon_limit_density(q_uc, SHANNON_K_CONSERVATIVE)
    limit17 = shannon_limit_density(q_uc, SHANNON_K_COMMON)
    return {
        "charge_per_phase_nc": round(q_nc, 6),
        "charge_per_phase_uc": round(q_uc, 6),
        "charge_density_uc_cm2": round(density, 6),
        "shannon_k": round(k_actual, 4),
        "shannon_k_conservative": SHANNON_K_CONSERVATIVE,
        "shannon_k_common": SHANNON_K_COMMON,
        "shannon_margin_k15": round(k_actual - SHANNON_K_CONSERVATIVE, 4),
        "density_limit_k15_uc_cm2": round(limit15, 4),
        "density_limit_k17_uc_cm2": round(limit17, 4),
        "advisory_density_uc_cm2": ADVISORY_DENSITY_UC_CM2,
        "within_shannon_k15": k_actual <= SHANNON_K_CONSERVATIVE,
        "within_advisory_density": density <= ADVISORY_DENSITY_UC_CM2,
    }


def ecap_norm(recruitment: dict[str, float]) -> float:
    """归一化 ECAP 形状：大型髓鞘纤维贡献为主（0–1）。

    这是**形状模型**，不是 µV 绝对值；只用于比较不同参数下的相对大小。
    """
    r = recruitment
    raw = 0.55 * r.get("Abeta", 0.0) + 0.30 * r.get("Aalpha", 0.0) + 0.15 * r.get("Agamma", 0.0)
    return max(0.0, min(1.0, raw))


def neural_dose(
    current_ma: float,
    pulse_width_us: float,
    *,
    electrode_area_cm2: float = 0.10,
    frequency_hz: float = 20.0,
    target_recruitment: float = 0.5,
) -> dict:
    """核心入口：电流/脉宽/电极面积 → 纤维招募、ECAP、治疗窗、电荷安全。"""
    for name, v in (("current_ma", current_ma), ("pulse_width_us", pulse_width_us),
                    ("electrode_area_cm2", electrode_area_cm2), ("frequency_hz", frequency_hz)):
        if not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
            raise ValueError(f"{name} 必须为正的有限数")
    if not (0.0 < target_recruitment < 1.0):
        raise ValueError("target_recruitment 须在 (0,1)")

    fibers = {}
    recruitment: dict[str, float] = {}
    for f in FIBERS:
        rec = f.recruitment(current_ma, pulse_width_us)
        recruitment[f.key] = rec
        fibers[f.key] = {
            "name": f.name,
            "diameter_um": f.diameter_um,
            "chronaxie_us": f.chronaxie_us,
            "threshold_ma_at_pw": round(f.threshold_ma(pulse_width_us), 6),
            "recruitment": round(rec, 6),
            "role": f.role,
        }

    safety = charge_safety(current_ma, pulse_width_us, electrode_area_cm2)
    target_rec = recruitment[THERAPEUTIC]
    max_side_key = max(SIDE_EFFECT, key=lambda k: recruitment[k])
    max_side = recruitment[max_side_key]
    selectivity = target_rec / max(max_side, 1e-9)
    window_ok = target_rec >= target_recruitment and max_side <= 0.20

    # 达到目标 Aβ 招募所需的电流（同脉宽），用于逆向建议
    current_for_target = FIBER_BY_KEY[THERAPEUTIC].current_for(target_recruitment, pulse_width_us)

    warnings: list[str] = []
    if not safety["within_shannon_k15"]:
        warnings.append("电荷密度越过 Shannon k=1.5 保守边界：需降低电流/脉宽或增大电极面积。")
    if not safety["within_advisory_density"]:
        warnings.append(f"电荷密度 >{ADVISORY_DENSITY_UC_CM2} µC/cm² 实践参考上限。")
    if not window_ok:
        warnings.append(
            f"治疗窗未达成：Aβ 招募 {target_rec:.2f}，最大副作用纤维 "
            f"{max_side_key} 招募 {max_side:.2f}。"
        )
    if frequency_hz > 50:
        warnings.append("频率 >50 Hz 超出常见 VNS 实践范围，需说明依据。")

    return {
        "model": "vns-ecap-v0",
        "inputs": {
            "current_ma": current_ma, "pulse_width_us": pulse_width_us,
            "electrode_area_cm2": electrode_area_cm2, "frequency_hz": frequency_hz,
        },
        "fibers": fibers,
        "recruitment": {k: round(v, 6) for k, v in recruitment.items()},
        "ecap_norm": round(ecap_norm(recruitment), 6),
        "therapeutic_window": {
            "ok": bool(window_ok),
            "target_fiber": THERAPEUTIC,
            "target_recruitment": round(target_rec, 6),
            "max_side_fiber": max_side_key,
            "max_side_recruitment": round(max_side, 6),
            "selectivity_ratio": round(selectivity, 4),
            "recruitment_threshold": target_recruitment,
            "side_effect_limit": 0.20,
        },
        "charge_safety": safety,
        "inverse": {
            "current_ma_for_target": round(current_for_target, 6),
            "target_recruitment": target_recruitment,
            "note": "同脉宽下达到目标 Aβ 招募的估计电流；未考虑电极-神经距离与个体差异。",
        },
        "warnings": warnings,
        "assumptions": [
            "纤维阈值服从对数正态分布，sigma 为类别级假设。",
            "Weiss/Lapicque 阈值-脉宽关系；未含电极极化与组织阻抗。",
            "ECAP 为归一化形状模型，绝对幅值需实测标定。",
        ],
        "applicability": (
            "颈迷走神经袖套/血管内电极的量级估计；不适用于经皮耳迷走（阈值与几何不同）"
            "或颅内深部刺激。"
        ),
        "falsifier": (
            "用术中/术后 ECAP 增长曲线与纤维选择性数据对照；若招募曲线形状误差 >30% "
            "或副作用纤维排序不符，则本引擎降级为『参数敏感性工具』。"
        ),
        "disclaimer": DISCLAIMER,
    }


def ecap_curve(
    currents_ma: list[float],
    pulse_width_us: float,
    *,
    electrode_area_cm2: float = 0.10,
) -> list[dict]:
    """ECAP 增长曲线（归一化），用于与公开 ECAP 数据做形状对照。"""
    if not currents_ma:
        raise ValueError("currents_ma 不能为空")
    rows = []
    for i in currents_ma:
        d = neural_dose(i, pulse_width_us, electrode_area_cm2=electrode_area_cm2)
        rows.append({
            "current_ma": float(i),
            "ecap_norm": d["ecap_norm"],
            "abeta_recruitment": d["recruitment"]["Abeta"],
            "agamma_recruitment": d["recruitment"]["Agamma"],
            "charge_density_uc_cm2": d["charge_safety"]["charge_density_uc_cm2"],
            "within_shannon_k15": d["charge_safety"]["within_shannon_k15"],
        })
    return rows


def render(result: dict) -> str:
    lines = [
        "VNS / ECAP 神经剂量（降阶模型）",
        f"  输入：{result['inputs']['current_ma']} mA，{result['inputs']['pulse_width_us']} µs，"
        f"电极 {result['inputs']['electrode_area_cm2']} cm²",
        f"  归一化 ECAP：{result['ecap_norm']:.3f}",
        "  纤维招募：",
    ]
    for k, v in result["fibers"].items():
        lines.append(f"    {k:<8} {v['recruitment']:.3f}  ({v['role']})")
    w = result["therapeutic_window"]
    lines.append(f"  治疗窗：{'达成' if w['ok'] else '未达成'} "
                 f"(Aβ={w['target_recruitment']:.2f}, 最大副作用={w['max_side_fiber']} "
                 f"{w['max_side_recruitment']:.2f})")
    s = result["charge_safety"]
    lines.append(f"  电荷：{s['charge_per_phase_uc']:.4f} µC/phase，"
                 f"{s['charge_density_uc_cm2']:.2f} µC/cm²，Shannon k={s['shannon_k']:.2f}")
    for wmsg in result.get("warnings", []):
        lines.append(f"  ! {wmsg}")
    lines.append("  " + result["disclaimer"])
    return "\n".join(lines)
