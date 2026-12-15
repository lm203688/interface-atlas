"""CLI v2 入口的端到端测试：BOM、嵌套报告、Dose Card 落盘、离线验签."""
from __future__ import annotations

import json

from interface_atlas import cli, proof

PAYLOAD = {
    "text": "红光面板能抗衰老",
    "report": {"id": "cli-001", "modality": "photobiomodulation", "wavelength": "660nm"},
    "absolute": {"power_w": 0.5, "beam_area_cm2": 25, "depth_cm": 0.3,
                 "exposure_time_s": 600, "tissue": "skin_red"},
}


def _write(path, obj, *, bom=False):
    text = json.dumps(obj, ensure_ascii=False)
    path.write_text(text, encoding="utf-8-sig" if bom else "utf-8")
    return path


def test_spec_v2_cli_accepts_bom_and_nested_report(tmp_path, capsys):
    p = _write(tmp_path / "payload.json", PAYLOAD, bom=True)
    rc = cli.main(["spec-v2", "--file", str(p), "--as-json"])
    out = json.loads(capsys.readouterr().out)
    assert rc == 1  # 报告字段不足
    assert out["modality"] == "photobiomodulation"
    assert out["source_id"] == "cli-001"
    assert out["v2_coverage"] < 1.0


def test_dosecard_cli_writes_markdown_and_html(tmp_path, capsys):
    src = _write(tmp_path / "payload.json", PAYLOAD)
    md = tmp_path / "card.md"
    html = tmp_path / "card.html"
    assert cli.main(["dosecard", "--input", str(src), "--out", str(md)]) == 0
    assert cli.main(["dosecard", "--input", str(src), "--html", "--out", str(html)]) == 0
    capsys.readouterr()
    md_text = md.read_text(encoding="utf-8")
    assert "Dose Card" in md_text and "可验证指纹" in md_text
    assert html.read_text(encoding="utf-8").startswith("<!doctype html>")


def test_verify_cli_detects_tamper(tmp_path, capsys, monkeypatch):
    monkeypatch.setenv(proof.ENV_HMAC_KEY, "cli-verify-secret")
    payload = {"claim": "红光", "value": 1.0}
    doc = proof.prove(payload)
    pfile = _write(tmp_path / "payload.json", payload)
    dfile = _write(tmp_path / "proof.json", doc)
    assert cli.main(["verify", "--payload", str(pfile), "--proof", str(dfile)]) == 0
    assert json.loads(capsys.readouterr().out)["ok"] is True

    # 模拟 JS 往返：1.0 → 1 不应破坏验签
    pfile2 = _write(tmp_path / "payload2.json", {"claim": "红光", "value": 1})
    assert cli.main(["verify", "--payload", str(pfile2), "--proof", str(dfile)]) == 0
    capsys.readouterr()  # 排干第二次 verify 的输出，避免与后续解析串包

    pfile3 = _write(tmp_path / "payload3.json", {"claim": "蓝光", "value": 1})
    assert cli.main(["verify", "--payload", str(pfile3), "--proof", str(dfile)]) == 1
    assert json.loads(capsys.readouterr().out)["ok"] is False
