"""AgBOM（Agent 级物料清单）测试：工具清单指纹钉住（NSA 指南第 2 条）。

rug-pull / MCPoison 类攻击的本质是"已批准的工具定义被悄悄改掉"。
本测试保证：agbom.json 与当前代码的工具定义逐指纹一致，
任何未经重新生成的改动都会在这里爆出来。
"""
import json
import subprocess
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "scripts"))

from interface_atlas import mcp_server  # noqa: E402
import generate_agbom  # noqa: E402


def test_agbom_file_matches_code():
    """仓库内 agbom.json 与 generate_agbom.build_agbom() 零漂移。"""
    doc = json.loads((ROOT / "agbom.json").read_text(encoding="utf-8"))
    assert doc == generate_agbom.build_agbom()


def test_agbom_covers_all_tools():
    doc = generate_agbom.build_agbom()
    names = {t["name"] for t in doc["tools"]}
    assert names == {t["name"] for t in mcp_server._TOOLS}
    assert all(t["inputKeysClosed"] for t in doc["tools"])


def test_agbom_fingerprints_stable():
    doc1 = generate_agbom.build_agbom()
    doc2 = generate_agbom.build_agbom()
    assert doc1 == doc2  # 确定性生成：同一代码两次生成逐字节一致


def test_agbom_policies_and_datasources():
    doc = generate_agbom.build_agbom()
    assert doc["agent"]["networkEgress"] is False
    assert doc["agent"]["filesystemWrite"] is False
    srcs = {s["name"] for s in doc["dataSources"]}
    assert {"evidence-atlas", "l1-clauses"} <= srcs
    assert len(doc["policies"]) == 4


def test_agbom_check_script_passes():
    r = subprocess.run(
        [sys.executable, str(ROOT / "scripts" / "generate_agbom.py"), "--check"],
        capture_output=True, text=True, encoding="utf-8", errors="replace",
        cwd=ROOT)
    assert r.returncode == 0, (r.stdout or "") + (r.stderr or "")
    assert "零漂移" in r.stdout
