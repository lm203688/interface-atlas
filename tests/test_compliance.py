"""compliance 模块测试：EU AI Act 证据包的结构与可执行自检。

关键性质：checks 不是复述文档，而是真正去验证代码行为——
任何一条退化（meta 丢字段、工具描述去掉边界声明、schema 不再闭合、
工具被改动而 agbom.json 未重新生成）都会让对应 check 变 fail。
"""
from interface_atlas import cli, compliance, mcp_server, service


def test_pack_structure():
    doc = compliance.pack()
    assert set(doc) == {"meta", "result"}
    r = doc["result"]
    assert r["regulation"].startswith("Regulation (EU) 2024/1689")
    assert "不构成法律意见" in r["disclaimer"]
    assert len(r["articles"]) == 7
    assert {a["article"] for a in r["articles"]} >= {"Art.4", "Art.5", "Art.50"}
    assert len(r["checks"]) == 7


def test_all_checks_pass_in_repo():
    doc = compliance.pack()["result"]
    failed = [c["id"] for c in doc["checks"] if c["status"] == "fail"]
    assert failed == [], f"合规自检失败：{failed}"
    assert doc["all_passed"] is True


def test_every_tool_description_bounded():
    """Art.4：每个 MCP 工具描述必须含能力边界声明（清单见 compliance._BOUNDARY_MARKERS）。"""
    unbounded = [t["name"] for t in mcp_server._TOOLS
                 if not any(m in t["description"]
                            for m in compliance._BOUNDARY_MARKERS)]
    assert unbounded == []


def test_meta_in_every_wrapped_response():
    """Art.50：抽查三类响应，meta 五要素必须齐全。"""
    required = {"library", "version", "evidence_fingerprint",
                "evidence_count", "boundary"}
    for res in (service.meta(), compliance.pack()["meta"],
                service.claim_check("红光面板能抗衰老")["meta"]):
        assert required <= set(res)


def test_compliance_cli_exit_code(capsys):
    assert cli.main(["compliance"]) == 0
    import json
    doc = json.loads(capsys.readouterr().out)
    assert doc["result"]["all_passed"] is True


def test_compliance_mcp_tool():
    r = mcp_server.handle_message({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "compliance_pack", "arguments": {}}})
    assert r["result"]["isError"] is False
    assert r["result"]["structuredContent"]["result"]["all_passed"] is True


def test_compliance_mcp_rejects_args():
    r = mcp_server.handle_message({
        "jsonrpc": "2.0", "id": 1, "method": "tools/call",
        "params": {"name": "compliance_pack", "arguments": {"format": "pdf"}}})
    assert r["result"]["isError"] is True


def test_compliance_rest():
    from interface_atlas import webapp
    status, body, _ = webapp.route("GET", "/api/compliance", {}, {})
    assert status == 200
    import json
    doc = json.loads(body)
    assert doc["result"]["all_passed"] is True
