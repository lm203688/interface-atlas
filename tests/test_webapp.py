"""webapp 的端到端测试：起真实 HTTP 服务，逐端点核对与 CLI 内核一致."""
from __future__ import annotations

import json
import threading
import urllib.error
import urllib.request

import pytest

from interface_atlas import service, webapp


@pytest.fixture(scope="module")
def server():
    srv = webapp.make_server("127.0.0.1", 0)  # 随机空闲端口
    t = threading.Thread(target=srv.serve_forever, daemon=True)
    t.start()
    yield f"http://127.0.0.1:{srv.server_address[1]}"
    srv.shutdown()
    srv.server_close()
    t.join(timeout=5)


def _get(base, path):
    try:
        with urllib.request.urlopen(base + path, timeout=15) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def _post(base, path, payload):
    req = urllib.request.Request(base + path, data=json.dumps(payload).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    try:
        with urllib.request.urlopen(req, timeout=15) as r:
            return r.status, json.loads(r.read().decode("utf-8"))
    except urllib.error.HTTPError as e:
        return e.code, json.loads(e.read().decode("utf-8"))


def test_index_page_served(server):
    with urllib.request.urlopen(server + "/", timeout=15) as r:
        assert r.status == 200
        assert "interface-atlas" in r.read().decode("utf-8")


def test_meta_endpoint(server):
    status, d = _get(server, "/api/meta")
    assert status == 200
    assert d["version"] == service.meta()["version"]
    assert d["evidence_count"] == 103


def test_claim_endpoint_matches_kernel(server):
    """API 与 CLI 内核同源性：HTTP 返回值必须等于本地内核返回值."""
    status, d = _post(server, "/api/claim", {"text": "植入式迷走刺激能治疗类风湿关节炎"})
    assert status == 200
    kernel = service.claim_check("植入式迷走刺激能治疗类风湿关节炎")["result"]
    assert d["result"]["verdict"] == kernel["verdict"] == "SUPPORTED"
    assert d["result"]["matched_ids"] == kernel["matched_ids"]


def test_paramcheck_endpoint_out_of_window(server):
    status, d = _post(server, "/api/paramcheck",
                      {"payload": {"modality": "focused ultrasound",
                                   "mechanical_index": "2.4", "intensity": "15W/cm2"}})
    assert status == 200
    assert d["result"]["verdict"] == "OUT_OF_WINDOW"


def test_doseaudit_endpoint(server):
    status, d = _post(server, "/api/doseaudit",
                      {"payload": {"modality": "photobiomodulation", "wavelength": "660nm"}})
    assert status == 200
    assert d["result"]["reproducibility"] in ("not_reproducible", "underdetermined")


def test_dosefield_endpoint_three_modalities(server):
    for modality, params in [("light", {"preset": "muscle_nir"}),
                             ("ultrasound", {"preset": "tfus_transcranial"}),
                             ("electric", {"current_ma": 1.0})]:
        status, d = _post(server, "/api/dosefield", {"modality": modality, "params": params})
        assert status == 200, d
        assert d["result"]
    status, d = _post(server, "/api/dosefield", {"modality": "bogus", "params": {}})
    assert status == 400
    assert "参数错误" in d["error"]


def test_evidence_endpoint_filter(server):
    status, d = _get(server, "/api/evidence?modality=photobiomodulation")
    assert status == 200
    assert 0 < d["result"]["count"] < 103
    status, d = _get(server, "/api/evidence")
    assert d["result"]["count"] == 103


def test_headmodels_and_l3_endpoints(server):
    status, d = _get(server, "/api/headmodels")
    assert status == 200 and len(d["result"]["models"]) == 4
    status, d = _get(server, "/api/l3cases")
    assert status == 200 and len(d["result"]["cases"]) == 4


def test_report_endpoint(server):
    status, d = _post(server, "/api/report", {"text": "红光面板能抗衰老"})
    assert status == 200
    assert d["result"]["verdict"]["verdict"] == "REFUTED"
    assert d["result"]["related_evidence"]


def test_unknown_endpoint_404(server):
    status, d = _get(server, "/api/nope")
    assert status == 404
    assert "endpoints" in d


def test_bad_json_400(server):
    req = urllib.request.Request(server + "/api/claim", data=b"not-json",
                                 headers={"Content-Type": "application/json"}, method="POST")
    with pytest.raises(urllib.error.HTTPError) as e:
        urllib.request.urlopen(req, timeout=15)
    assert e.value.code == 400


# --- v2 产品层端点 -----------------------------------------------------------

def test_v2_spec_validate_endpoint(server):
    status, d = _post(server, "/api/spec-v2/validate",
                      {"payload": {"id": "web", "modality": "photobiomodulation",
                                   "measured_power": "0.5 W"}})
    assert status == 200
    assert 0.0 < d["result"]["v2_coverage"] <= 1.0
    assert "standards" in d["result"]


def test_v2_absolute_dose_endpoint(server):
    status, d = _post(server, "/api/absolute-dose", {"params": {
        "power_w": 0.5, "beam_area_cm2": 25, "depth_cm": 0.3,
        "exposure_time_s": 600, "tissue": "skin_red"}})
    assert status == 200
    assert d["result"]["target"]["energy_density_j_cm3"] > 0
    status, d = _post(server, "/api/absolute-dose", {"params": {"power_w": 1}})
    assert status == 400 and "参数错误" in d["error"]


def test_v2_exposure_and_vns_endpoints(server):
    status, d = _post(server, "/api/exposure",
                      {"operator": "mechanical", "params": {"pressure_pa": 2000}})
    assert status == 200 and d["result"]["activation_probability"] > 0
    status, d = _post(server, "/api/vns", {"params": {
        "current_ma": 1.5, "pulse_width_us": 250, "currents_ma": [0.5, 1.5, 3]}})
    assert status == 200
    assert d["result"]["dose"]["ecap_norm"] > 0
    assert len(d["result"]["ecap_curve"]) == 3


def test_v2_dosecard_and_verify_endpoints(server):
    status, d = _post(server, "/api/dosecard", {
        "text": "红光面板能抗衰老",
        "absolute": {"power_w": 0.5, "beam_area_cm2": 25, "depth_cm": 0.3,
                     "exposure_time_s": 600},
    })
    assert status == 200
    card = d["result"]["card"]
    assert card["claim"]["verdict"] == "REFUTED"
    assert d["result"]["markdown"]
    status, v = _post(server, "/api/verify-card", {"card": card})
    assert status == 200 and v["result"]["ok"] is True

    req = urllib.request.Request(server + "/api/dosecard.html",
                                 data=json.dumps({"text": "红光面板能抗衰老"}).encode("utf-8"),
                                 headers={"Content-Type": "application/json"}, method="POST")
    with urllib.request.urlopen(req, timeout=15) as r:
        assert r.status == 200
        assert "dose card" in r.read().decode("utf-8").lower()


def test_v2_metadata_endpoints(server):
    status, d = _get(server, "/api/spec-v2")
    assert status == 200 and d["result"]["schema"]["properties"]["measured_power"]
    status, d = _get(server, "/api/operators")
    assert status == 200 and len(d["result"]["operators"]) == 5
