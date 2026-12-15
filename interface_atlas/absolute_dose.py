"""绝对光剂量：从「功率计实测值」到「靶区绝对能量密度」.

为什么需要这一层
----------------
`light_field` 输出的是**相对**剂量场（表面归一化 = 1）。相对剂量可以比较
不同深度/不同组织，但不能回答「靶区到底吸收了多少 J/cm³」，也不能与体模
实测逐点对照。本模块把三件事接起来：

    实测功率 W  →  表面辐照度 W/cm²  →  P1 相对光通量  →  靶区绝对剂量

并显式传播不确定度（功率、光斑、光学参数、深度、模型系统偏差），给出
95% 区间。**没有实测功率就不称绝对剂量**——这是本模块的硬门禁。

诚实边界
--------
* 仍是一维/半无限均匀介质 P1 降阶模型，不是三维 MC/FEM；
* P1 相对 1D MC 有约 +15.3% 系统偏差（见 `l2_validation_report.json`），
  因此把该偏差作为**系统不确定度**计入，而不是偷偷修正；
* 未做体模实测标定；绝对剂量的"绝对"仅相对于实测表面功率成立；
* 不构成临床剂量处方。

单位约定：长度 cm，功率 W，能量密度 J/cm³，吸收系数 1/cm。
"""
from __future__ import annotations

import math
from dataclasses import dataclass

from . import light_field

DISCLAIMER = (
    "绝对光剂量降阶模型：基于实测表面功率 + P1 扩散近似，非三维 MC/FEM、"
    "未做体模标定；输出带 95% 不确定度区间，不构成临床处方或疗效承诺。"
)

MODEL_BIAS_REL = 0.153  # P1 vs 1D MC 的系统偏差，作为不确定度而非修正


@dataclass(frozen=True)
class SurfaceDose:
    power_w: float
    beam_area_cm2: float
    effective_area_cm2: float
    distance_cm: float
    irradiance_w_cm2: float
    irradiance_rel_unc: float
    measured: bool
    warnings: tuple[str, ...]

    def as_dict(self) -> dict:
        return {
            "power_w": self.power_w,
            "beam_area_cm2": self.beam_area_cm2,
            "effective_area_cm2": round(self.effective_area_cm2, 6),
            "distance_cm": self.distance_cm,
            "irradiance_w_cm2": round(self.irradiance_w_cm2, 6),
            "irradiance_mw_cm2": round(self.irradiance_w_cm2 * 1000.0, 4),
            "irradiance_rel_unc": round(self.irradiance_rel_unc, 4),
            "measured": self.measured,
            "warnings": list(self.warnings),
        }


def surface_irradiance(
    power_w: float,
    beam_area_cm2: float,
    *,
    distance_cm: float = 0.0,
    divergence_half_angle_deg: float = 0.0,
    measured: bool = True,
    power_rel_unc: float = 0.05,
    area_rel_unc: float = 0.03,
) -> SurfaceDose:
    """实测功率 + 光斑面积 → 表面辐照度（含距离/发散扩展）。

    measured=False 表示用设备设定功率：仍计算，但明确降级为"标称值"。
    """
    for name, v in (("power_w", power_w), ("beam_area_cm2", beam_area_cm2)):
        if not isinstance(v, (int, float)) or not math.isfinite(v) or v <= 0:
            raise ValueError(f"{name} 必须为正的有限数")
    if distance_cm < 0:
        raise ValueError("distance_cm 不能为负")
    if not (0.0 <= divergence_half_angle_deg < 90.0):
        raise ValueError("divergence_half_angle_deg 须在 [0, 90) 度")
    if not (0.0 <= power_rel_unc < 1.0) or not (0.0 <= area_rel_unc < 1.0):
        raise ValueError("相对不确定度须在 [0, 1)")

    area = float(beam_area_cm2)
    if distance_cm > 0 and divergence_half_angle_deg > 0:
        r0 = math.sqrt(area / math.pi)
        r = r0 + distance_cm * math.tan(math.radians(divergence_half_angle_deg))
        area = math.pi * r * r

    irradiance = float(power_w) / area
    rel_unc = math.sqrt(power_rel_unc ** 2 + area_rel_unc ** 2)
    warnings: list[str] = []
    if not measured:
        warnings.append("使用设备设定功率而非功率计实测值：结果只能称『标称剂量』。")
    if divergence_half_angle_deg == 0 and distance_cm > 0:
        warnings.append("未给出光束发散角：按准直光束处理，远距离时可能高估辐照度。")
    return SurfaceDose(
        power_w=float(power_w), beam_area_cm2=float(beam_area_cm2),
        effective_area_cm2=area, distance_cm=float(distance_cm),
        irradiance_w_cm2=irradiance, irradiance_rel_unc=rel_unc,
        measured=bool(measured), warnings=tuple(warnings),
    )


def _resolve_tissue(tissue) -> light_field.TissueOptics:
    if isinstance(tissue, light_field.TissueOptics):
        return tissue
    if isinstance(tissue, str):
        if tissue not in light_field.TISSUE_PRESETS:
            raise ValueError(f"未知组织预设 {tissue!r}；可用：{', '.join(light_field.TISSUE_PRESETS)}")
        return light_field.TISSUE_PRESETS[tissue]
    raise ValueError("tissue 须为 TissueOptics 或预设名")


def _rel_fluence(depth_cm: float, tissue: light_field.TissueOptics, geometry: str) -> float:
    """复用 light_field 的公开正向解，避免第二套物理实现。"""
    res = light_field.dose_field(
        tissue, depths_cm=[float(depth_cm)], target_depth_cm=float(depth_cm),
        geometry=geometry,
    )
    return res.points[0].fluence_rel


def _depth_uncertainty(
    depth_cm: float, tissue: light_field.TissueOptics, rel: float,
    *, mu_a_rel_unc: float, depth_unc_cm: float, model_bias_rel: float,
    surface_rel_unc: float,
) -> tuple[float, dict[str, float]]:
    """一阶误差传播：返回相对不确定度与预算。

    ln f 对 μa 的敏感度 ≈ −z · dμeff/dμa；对深度的敏感度 ≈ −μeff。
    """
    coeff = light_field.optical_coefficients(tissue)
    mu_eff = coeff["mu_eff"]
    dmu_eff_dmu_a = 3.0 * (2.0 * tissue.mu_a + tissue.mu_s_prime) / (2.0 * mu_eff)
    # μa 的相对不确定度 → ln f 的敏感度
    s_mu_a = depth_cm * dmu_eff_dmu_a * tissue.mu_a * mu_a_rel_unc
    s_depth = mu_eff * depth_unc_cm
    budget = {
        "surface_power_and_area": surface_rel_unc,
        "tissue_optics_mu_a": abs(s_mu_a),
        "target_depth": abs(s_depth),
        "model_bias_p1_vs_mc": model_bias_rel,
    }
    total = math.sqrt(sum(v * v for v in budget.values()))
    return total, {k: round(v, 4) for k, v in budget.items()}


def absolute_dose(
    power_w: float,
    beam_area_cm2: float,
    depth_cm: float,
    exposure_time_s: float,
    *,
    tissue="muscle_nir",
    distance_cm: float = 0.0,
    divergence_half_angle_deg: float = 0.0,
    geometry: str = "plane",
    measured_power: bool = True,
    power_rel_unc: float = 0.05,
    area_rel_unc: float = 0.03,
    mu_a_rel_unc: float = 0.20,
    depth_unc_cm: float = 0.05,
    model_bias_rel: float = MODEL_BIAS_REL,
    depth_profile_cm: tuple[float, ...] | list[float] | None = None,
    z_95: float = 1.96,
) -> dict:
    """计算靶区绝对光剂量（W/cm³、J/cm³）与 95% 不确定度。

    参数
    ----
    power_w / beam_area_cm2 : 功率计实测功率与光斑面积（不是设备设定值）
    depth_cm / exposure_time_s : 靶区深度与照射时长
    tissue : 组织预设名或 TissueOptics
    measured_power : False 时降级为标称剂量并给出警告
    """
    if depth_cm <= 0:
        raise ValueError("depth_cm 必须 > 0")
    if exposure_time_s <= 0:
        raise ValueError("exposure_time_s 必须 > 0")
    if geometry not in ("plane", "point"):
        raise ValueError("geometry 只能是 'plane' 或 'point'")
    if not (0.0 <= model_bias_rel < 1.0):
        raise ValueError("model_bias_rel 须在 [0, 1)")

    t = _resolve_tissue(tissue)
    surf = surface_irradiance(
        power_w, beam_area_cm2, distance_cm=distance_cm,
        divergence_half_angle_deg=divergence_half_angle_deg,
        measured=measured_power, power_rel_unc=power_rel_unc,
        area_rel_unc=area_rel_unc,
    )

    rel = _rel_fluence(depth_cm, t, geometry)
    fluence_w = surf.irradiance_w_cm2 * rel                  # W/cm²
    absorption_w = t.mu_a * fluence_w                        # W/cm³
    energy_density = absorption_w * exposure_time_s          # J/cm³

    rel_unc, budget = _depth_uncertainty(
        depth_cm, t, rel, mu_a_rel_unc=mu_a_rel_unc,
        depth_unc_cm=depth_unc_cm, model_bias_rel=model_bias_rel,
        surface_rel_unc=surf.irradiance_rel_unc,
    )
    half_95 = z_95 * rel_unc
    warnings = list(surf.warnings)
    if isinstance(tissue, str):
        warnings.append("组织光学参数为预设近似值；绝对剂量须用实测/反演 μa、μs′ 替换后重算。")
    if not measured_power:
        warnings.append("未使用实测功率：不得对外称『绝对剂量』。")
    if rel < 0.01:
        warnings.append("靶区相对光通量 <1%：深度可能超出该波长/组织的可信范围。")

    profile = None
    if depth_profile_cm:
        depths = sorted(float(d) for d in depth_profile_cm)
        if not depths or depths[0] <= 0:
            raise ValueError("depth_profile_cm 必须为正且非空")
        rows = []
        for d in depths:
            r = _rel_fluence(d, t, geometry)
            fl = surf.irradiance_w_cm2 * r
            ab = t.mu_a * fl
            u, _ = _depth_uncertainty(
                d, t, r, mu_a_rel_unc=mu_a_rel_unc, depth_unc_cm=depth_unc_cm,
                model_bias_rel=model_bias_rel, surface_rel_unc=surf.irradiance_rel_unc,
            )
            rows.append({
                "depth_cm": round(d, 5),
                "fluence_w_cm2": round(fl, 6),
                "absorption_w_cm3": round(ab, 8),
                "energy_density_j_cm3": round(ab * exposure_time_s, 8),
                "rel_uncertainty": round(u, 4),
                "lower95_j_cm3": round(max(0.0, ab * exposure_time_s * (1 - z_95 * u)), 8),
                "upper95_j_cm3": round(ab * exposure_time_s * (1 + z_95 * u), 8),
            })
        profile = rows

    return {
        "model": "absolute-light-p1-v1",
        "surface": surf.as_dict(),
        "tissue": {
            "name": t.name, "mu_a_per_cm": t.mu_a,
            "mu_s_prime_per_cm": t.mu_s_prime, "g": t.g, "n": t.n,
            "source": "preset/approx" if isinstance(tissue, str) else "user-supplied",
        },
        "target": {
            "depth_cm": depth_cm,
            "relative_fluence": round(rel, 6),
            "fluence_w_cm2": round(fluence_w, 6),
            "absorption_w_cm3": round(absorption_w, 8),
            "exposure_time_s": exposure_time_s,
            "energy_density_j_cm3": round(energy_density, 8),
            "energy_density_lower95_j_cm3": round(max(0.0, energy_density * (1 - half_95)), 8),
            "energy_density_upper95_j_cm3": round(energy_density * (1 + half_95), 8),
            "relative_uncertainty": round(rel_unc, 4),
            "uncertainty_budget": budget,
            "z_95": z_95,
        },
        "depth_profile": profile,
        "applicability": (
            "半无限均匀介质、宽场/点源轴向；适用 630–850 nm 皮肤/肌肉/脂肪近似；"
            "不适用于颅骨内多层异质、强散射横向输运或非线性效应。"
        ),
        "falsifier": (
            "用积分球/体模实测表面反射率与靶区剂量；若与预测相差 >25% 且无法由"
            "光学参数或深度误差解释，则本绝对剂量层应降级为『相对剂量』。"
        ),
        "warnings": warnings,
        "disclaimer": DISCLAIMER,
    }

def render(result: dict) -> str:
    t = result["target"]
    s = result["surface"]
    lines = [
        "绝对光剂量（P1 + 实测表面功率）",
        f"  表面辐照度：{s['irradiance_w_cm2']:.4f} W/cm² "
        f"（{s['irradiance_mw_cm2']:.1f} mW/cm²，±{s['irradiance_rel_unc']:.1%}）",
        f"  靶区深度：{t['depth_cm']} cm  相对光通量：{t['relative_fluence']:.4f}",
        f"  靶区吸收功率密度：{t['absorption_w_cm3']:.6f} W/cm³",
        f"  靶区能量密度：{t['energy_density_j_cm3']:.6f} J/cm³ "
        f"[95%: {t['energy_density_lower95_j_cm3']:.6f}, "
        f"{t['energy_density_upper95_j_cm3']:.6f}]",
        f"  相对不确定度：{t['relative_uncertainty']:.1%}",
    ]
    for w in result.get("warnings", []):
        lines.append(f"  ! {w}")
    lines.append("  " + result["disclaimer"])
    return "\n".join(lines)
