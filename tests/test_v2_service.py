"""v2 服务层测试：三入口共享内核的新能力与边界."""
from __future__ import annotations

import pytest

from interface_atlas import proof, service

PBM = {
    "id": "svc-pbm", "modality": "photobiomodulation",
    "pulse_width": "CW", "duty_cycle": "10%", "treatment_frequency": "3 sessions/week",
    "sessions_total": "12", "cumulative_fluence": "120 J/cm2",
    "light_source_type": "led", "spectral_bandwidth": "20 nm",
    "measured_power": "0.5 W", "point_count": "8", "treatment_area": "20 cm2",
}


def test_service_spec_v2_validate():
    r = service.spec_v2_validate(PBM)["result"]
    assert r["v2_coverage"] == 1.0
    assert r["v1_audit"]["modality"] == "photobiomodulation"


def test_service_spec_v2_requires_modality():
    with pytest.raises(ValueError):
        service.spec_v2_validate({"id": "x"})


def test_service_absolute_dose_and_bounds():
    r = service.absolute_light_dose({
        "power_w": 0.5, "beam_area_cm2": 25, "depth_cm": 0.3,
        "exposure_time_s": 600, "tissue": "skin_red",
        "depth_profile_cm": [0.05, 0.3, 0.6],
    })["result"]
    assert r["target"]["energy_density_j_cm3"] > 0
    assert len(r["depth_profile"]) == 3
    with pytest.raises(ValueError):
        service.absolute_light_dose({"beam_area_cm2": 25})
    with pytest.raises(ValueError):
        service.absolute_light_dose({"power_w": -1, "beam_area_cm2": 25,
                                     "depth_cm": 0.3, "exposure_time_s": 60})


def test_service_vns_with_curve():
    r = service.vns_neural_dose({
        "current_ma": 1.5, "pulse_width_us": 250, "electrode_area_cm2": 0.1,
        "currents_ma": [0.5, 1.5, 3.0],
    })["result"]
    assert r["dose"]["ecap_norm"] > 0
    assert len(r["ecap_curve"]) == 3
    with pytest.raises(ValueError):
        service.vns_neural_dose({"currents_ma": [1, 2]})


def test_service_exposure_and_catalog():
    r = service.exposure_operator("receptor", {"concentration": 10, "kd": 10})["result"]
    assert r["occupancy"] == pytest.approx(0.5)
    names = {o["operator"] for o in service.exposure_operators()["result"]["operators"]}
    assert {"photochemical", "photothermal", "mechanical", "electrical", "receptor"} <= names
    with pytest.raises(ValueError):
        service.exposure_operator("magic", {})


def test_service_dose_card_and_verify(monkeypatch):
    monkeypatch.setenv(proof.ENV_HMAC_KEY, "service-card-secret")
    out = service.dose_card({
        "text": "红光面板能抗衰老",
        "report": {"id": "svc-pbm", "modality": "photobiomodulation", "wavelength": "660nm"},
        "absolute": {"power_w": 0.5, "beam_area_cm2": 25, "depth_cm": 0.3,
                     "exposure_time_s": 600, "tissue": "skin_red"},
        "vns": {"current_ma": 1.5, "pulse_width_us": 250},
        "generated_utc": "2026-12-07T00:00:00+00:00",
    })["result"]
    card = out["card"]
    assert card["claim"]["verdict"] == "REFUTED"
    assert card["dose"]["kind"] == "absolute_light"
    assert "Dose Card" in out["markdown"]
    assert service.verify_card(card)["result"]["ok"] is True

    with pytest.raises(ValueError):
        service.dose_card({"text": ""})
    with pytest.raises(ValueError):
        service.dose_card({"text": "红光", "report": {"id": "x"}})
