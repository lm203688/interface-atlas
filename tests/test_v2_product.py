"""v2 产品层测试：标准对齐 / 绝对剂量 / 暴露算子 / VNS / 证明 / Dose Card."""
from __future__ import annotations

import copy
import json
import math
from pathlib import Path

import pytest

from interface_atlas import (absolute_dose, claimcheck, dose_card, exposure,
                             proof, spec_v2, vns)

ROOT = Path(__file__).resolve().parents[1]


# ---------------------------------------------------------------------------
# 规范 v2
# ---------------------------------------------------------------------------

PBM_FULL = {
    "id": "t-pbm-1", "modality": "photobiomodulation",
    "pulse_width": "CW", "duty_cycle": "10%",
    "treatment_frequency": "3 sessions/week", "sessions_total": "12",
    "cumulative_fluence": "48 J/cm2", "light_source_type": "led",
    "spectral_bandwidth": "20 nm", "measured_power": "0.5 W",
    "point_count": "8", "treatment_area": "20 cm2",
}


def test_spec_v2_complete_report_passes():
    r = spec_v2.validate(PBM_FULL)
    assert r["ok"] is True
    assert r["v2_coverage"] == 1.0
    assert r["missing_v2"] == []
    assert r["modality"] == "photobiomodulation"


def test_spec_v2_missing_grouped_by_standard():
    r = spec_v2.validate({"id": "x", "modality": "photobiomodulation"})
    assert r["ok"] is False
    assert r["v2_coverage"] == 0.0
    assert "WALT-PBM-2026" in r["missing_by_standard"]
    assert "measured_power" in r["missing_by_standard"]["WALT-PBM-2026"]
    assert r["v1_audit"]["completeness_score"] < 0.2


def test_spec_v2_unknown_modality_fails_closed():
    r = spec_v2.validate({"modality": "telepathy"})
    assert r["ok"] is False
    assert "未知模态" in r["error"]


def test_spec_v2_schema_has_fields_and_standards():
    s = spec_v2.schema()
    assert s["$id"].endswith("dose_report_v2.schema.json")
    assert "measured_power" in s["properties"]
    assert "thermal_index" in s["properties"]
    assert s["properties"]["light_source_type"]["enum"] == ["laser", "led", "other"]
    assert s["x-standard-map"]["charge_density"]
    assert "WALT-PBM-2026" in s["x-standard-versions"]


def test_spec_v2_render_mentions_gaps():
    text = spec_v2.render(spec_v2.validate({"modality": "focused ultrasound"}))
    assert "v2" in text and "ITRUSST" in text


def test_static_v2_schema_matches_generated():
    static = json.loads((ROOT / "schema" / "dose_report_v2.schema.json").read_text(encoding="utf-8"))
    assert static == spec_v2.schema(), "schema/dose_report_v2.schema.json 与代码漂移，请重新生成"


# ---------------------------------------------------------------------------
# 绝对剂量
# ---------------------------------------------------------------------------

def test_surface_irradiance_simple():
    s = absolute_dose.surface_irradiance(1.0, 1.0)
    assert s.irradiance_w_cm2 == pytest.approx(1.0)
    assert s.measured is True
    assert s.irradiance_rel_unc > 0


def test_surface_irradiance_distance_expansion_reduces():
    near = absolute_dose.surface_irradiance(1.0, 1.0, distance_cm=10.0,
                                            divergence_half_angle_deg=10.0)
    assert near.irradiance_w_cm2 < 1.0
    assert near.effective_area_cm2 > 1.0


def test_surface_irradiance_rejects_nonpositive():
    with pytest.raises(ValueError):
        absolute_dose.surface_irradiance(0, 1.0)
    with pytest.raises(ValueError):
        absolute_dose.surface_irradiance(1.0, -2.0)


def test_absolute_dose_numbers_and_interval():
    r = absolute_dose.absolute_dose(
        1.0, 1.0, 0.5, 60.0, tissue="muscle_nir",
        depth_profile_cm=(0.1, 0.5, 1.0),
    )
    t = r["target"]
    assert t["fluence_w_cm2"] <= 1.0 + 1e-9
    assert t["absorption_w_cm3"] > 0
    assert t["energy_density_j_cm3"] > 0
    assert t["energy_density_lower95_j_cm3"] <= t["energy_density_j_cm3"]
    assert t["energy_density_upper95_j_cm3"] >= t["energy_density_j_cm3"]
    assert t["relative_uncertainty"] > 0.15  # 含 15.3% 模型偏差
    assert len(r["depth_profile"]) == 3
    assert r["depth_profile"][0]["energy_density_j_cm3"] > r["depth_profile"][-1]["energy_density_j_cm3"]


def test_absolute_dose_setpoint_is_downgraded():
    r = absolute_dose.absolute_dose(1.0, 1.0, 0.5, 60.0, measured_power=False)
    assert any("标称" in w or "实测" in w for w in r["warnings"])


def test_absolute_dose_rejects_bad_inputs():
    with pytest.raises(ValueError):
        absolute_dose.absolute_dose(1.0, 1.0, 0.0, 60.0)
    with pytest.raises(ValueError):
        absolute_dose.absolute_dose(1.0, 1.0, 0.5, 0.0)
    with pytest.raises(ValueError):
        absolute_dose.absolute_dose(1.0, 1.0, 0.5, 60.0, tissue="nope")


# ---------------------------------------------------------------------------
# 暴露算子
# ---------------------------------------------------------------------------

def test_photochemical_energy_and_units():
    r = exposure.evaluate("photochemical", {
        "fluence_j_cm2": 10.0, "wavelength_nm": 660.0,
        "mu_a_per_cm": 1.0, "exposure_time_s": 60.0,
    })
    assert r["absorbed_energy_density_j_cm3"] == pytest.approx(10.0)
    assert 0.5 <= r["action_weight"] <= 1.0
    assert r["photon_absorption_rate_per_cm3_s"] > 0
    assert r["hypothesis_only"] is True
    assert r["evidence_ids"]


def test_photothermal_scales_with_energy():
    a = exposure.evaluate("photothermal", {"absorption_w_cm3": 1.0, "exposure_time_s": 60.0})
    b = exposure.evaluate("photothermal", {"absorption_w_cm3": 2.0, "exposure_time_s": 60.0})
    assert b["delta_t_c"] == pytest.approx(2 * a["delta_t_c"], rel=1e-3)
    assert a["cem43_min"] >= 0


def test_mechanical_and_electrical_monotonic():
    m1 = exposure.evaluate("mechanical", {"pressure_pa": 1000.0})
    m2 = exposure.evaluate("mechanical", {"pressure_pa": 5000.0})
    assert m2["activation_probability"] > m1["activation_probability"]
    e1 = exposure.evaluate("electrical", {"field_v_per_m": 5.0})
    e2 = exposure.evaluate("electrical", {"field_v_per_m": 50.0})
    assert e2["activation_probability"] > e1["activation_probability"]
    assert e2["polarization_mv"] > e1["polarization_mv"]


def test_receptor_half_occupancy_at_kd():
    r = exposure.evaluate("receptor", {"concentration": 10.0, "kd": 10.0})
    assert r["occupancy"] == pytest.approx(0.5)


def test_exposure_rejects_unknown_and_bad_params():
    with pytest.raises(ValueError):
        exposure.evaluate("magic", {})
    with pytest.raises(ValueError):
        exposure.evaluate("photochemical", {"fluence_j_cm2": 1.0, "wavelength_nm": 660,
                                            "mu_a_per_cm": 1.0, "prompt_override": "x"})
    with pytest.raises(ValueError):
        exposure.evaluate("photochemical", {"fluence_j_cm2": 1.0})
    assert exposure.catalog()


# ---------------------------------------------------------------------------
# VNS
# ---------------------------------------------------------------------------

def test_vns_recruitment_increases_with_current():
    lo = vns.neural_dose(0.2, 100.0)
    hi = vns.neural_dose(2.0, 100.0)
    assert hi["recruitment"]["Abeta"] > lo["recruitment"]["Abeta"]
    assert hi["charge_safety"]["charge_density_uc_cm2"] > lo["charge_safety"]["charge_density_uc_cm2"]


def test_vns_threshold_scales_with_pulse_width():
    f = vns.FIBER_BY_KEY["Abeta"]
    assert f.threshold_ma(50.0) > f.threshold_ma(200.0)


def test_vns_charge_and_safety_consistency():
    r = vns.neural_dose(1.0, 100.0, electrode_area_cm2=0.10)
    s = r["charge_safety"]
    assert s["charge_per_phase_uc"] == pytest.approx(0.1)
    assert s["charge_density_uc_cm2"] == pytest.approx(1.0)
    assert s["shannon_k"] == pytest.approx(math.log10(0.1) + math.log10(1.0))
    assert s["within_shannon_k15"] is True


def test_vns_inverse_hits_target():
    r = vns.neural_dose(1.0, 100.0, target_recruitment=0.5)
    i = r["inverse"]["current_ma_for_target"]
    got = vns.FIBER_BY_KEY["Abeta"].recruitment(i, 100.0)
    assert got == pytest.approx(0.5, abs=0.02)


def test_vns_curve_and_bad_inputs():
    rows = vns.ecap_curve([0.1, 0.5, 1.0, 2.0], 100.0)
    assert len(rows) == 4
    assert rows[-1]["ecap_norm"] >= rows[0]["ecap_norm"]
    with pytest.raises(ValueError):
        vns.neural_dose(0, 100.0)
    with pytest.raises(ValueError):
        vns.neural_dose(1.0, 0)
    with pytest.raises(ValueError):
        vns.neural_dose(1.0, 100.0, target_recruitment=1.5)


# ---------------------------------------------------------------------------
# 证明层
# ---------------------------------------------------------------------------

def test_proof_roundtrip_and_tamper(monkeypatch):
    monkeypatch.setenv(proof.ENV_HMAC_KEY, "unit-test-secret")
    payload = {"claim": "红光", "result": [1, 2, 3]}
    p = proof.prove(payload)
    assert p["signature"]["secure"] is True
    assert proof.verify(payload, p)["ok"] is True

    tampered = copy.deepcopy(payload)
    tampered["result"].append(4)
    assert proof.verify(tampered, p)["ok"] is False

    bad = copy.deepcopy(p)
    bad["payload_sha256"] = "0" * 64
    assert proof.verify(payload, bad)["ok"] is False


def test_canonical_json_is_stable():
    a = proof.canonical_json({"b": 1, "a": [2, {"d": 3, "c": 4}]})
    b = proof.canonical_json({"a": [2, {"c": 4, "d": 3}], "b": 1})
    assert a == b


def test_proof_survives_json_float_int_normalization(monkeypatch):
    """JavaScript 等解析器会把 1.0 变成 1；证明不能因此误报篡改。"""
    monkeypatch.setenv(proof.ENV_HMAC_KEY, "float-normalization-secret")
    payload = {"a": 1.0, "b": [2.0, 3.5], "c": {"d": -0.0, "e": True}}
    p = proof.prove(payload)
    js_roundtrip = {"a": 1, "b": [2, 3.5], "c": {"d": 0, "e": True}}
    assert proof.verify(js_roundtrip, p)["ok"] is True


def test_ed25519_when_configured(monkeypatch):
    pytest.importorskip("cryptography")
    monkeypatch.setenv(proof.ENV_ED25519_SEED, "11" * 32)
    payload = {"x": 1}
    p = proof.prove(payload)
    assert p["signature"]["alg"] == "ed25519"
    assert proof.verify(payload, p)["ok"] is True
    assert proof.verify({"x": 2}, p)["ok"] is False


# ---------------------------------------------------------------------------
# Dose Card
# ---------------------------------------------------------------------------

def test_dose_card_build_markdown_html_verify(monkeypatch):
    monkeypatch.setenv(proof.ENV_HMAC_KEY, "card-test-secret")
    claim = claimcheck.check("红光面板能抗衰老")
    absolute = absolute_dose.absolute_dose(1.0, 1.0, 0.5, 60.0)
    v2 = spec_v2.validate(PBM_FULL)
    card = dose_card.build(
        claim_text="红光面板能抗衰老", claim_result=claim,
        absolute=absolute, spec_v2=v2, generated_utc="2026-12-07T00:00:00+00:00",
    )
    assert card["claim"]["verdict"] == "REFUTED"
    md = dose_card.to_markdown(card)
    assert "Dose Card" in md and "可验证指纹" in md
    html = dose_card.to_html(card)
    assert html.startswith("<!doctype html>") and "payload SHA256" in html
    assert dose_card.verify_card(card)["ok"] is True

    broken = copy.deepcopy(card)
    broken["claim"]["verdict"] = "SUPPORTED"
    assert dose_card.verify_card(broken)["ok"] is False


def test_dose_card_with_vns():
    claim = claimcheck.check("植入式迷走刺激能治疗类风湿关节炎")
    v = vns.neural_dose(1.5, 250.0, electrode_area_cm2=0.10)
    card = dose_card.build(
        claim_text="植入式迷走刺激能治疗类风湿关节炎", claim_result=claim,
        vns_result=v, generated_utc="2026-12-07T00:00:00+00:00",
    )
    assert card["dose"]["kind"] == "vns_neural"
    assert "µC/cm²" in dose_card.to_markdown(card)
