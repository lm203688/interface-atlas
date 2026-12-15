"""Dose Card：一页可带走的「剂量 + 证据 + 缺口 + 可验证指纹」.

设计目标
--------
把一次评估压缩成一页纸，供科研人员、设备评估者、监管/合规研究者直接使用：
  1. Claim      宣称与四级判定（含反证与推翻条件）；
  2. Evidence   命中的证据条目（等级、终点、来源）；
  3. Dose       靶区剂量 / 区间 / 适用域（若有）；
  4. Gaps       缺失字段，按标准分组（若有 v2 校验）；
  5. Verify     内容哈希 + 签名，可离线校验；
  6. Boundary   明确不做医疗建议与疗效承诺。

输出三种形态：JSON（机器）、Markdown（文档）、HTML（自包含、可打印/分享）。
"""
from __future__ import annotations

import html
from datetime import datetime, timezone

from . import evidence as evidence_mod
from . import proof as proof_mod

CARD_VERSION = "1.0"

BOUNDARY = (
    "本 Dose Card 是科研与产品评估产物：剂量为降阶模型输出，证据等级不等于疗效，"
    "缺失字段不等于无效；不构成医疗建议、监管结论或投资建议。"
)

_GRADE_LABEL = {
    "A": "A 级（人体/监管强证据）",
    "B": "B 级（人体或高质量临床前）",
    "C": "C 级（机制/低等级）",
    "D": "D 级（间接/推断）",
}


def _truncate(text: str, n: int = 120) -> str:
    s = str(text or "").strip()
    return s if len(s) <= n else s[: n - 1] + "…"


def _enrich(ids: list[str], rows: list[dict] | None) -> list[dict]:
    if not ids:
        return []
    pool = rows if rows is not None else evidence_mod.load()
    by_id = {r.get("id"): r for r in pool}
    out = []
    for i in ids:
        r = by_id.get(i)
        if not r:
            out.append({"id": i, "note": "证据库中未找到该 ID"})
            continue
        out.append({
            "id": i,
            "modality": r.get("modality", ""),
            "endpoint": _truncate(r.get("endpoint", ""), 160),
            "grade": r.get("evidence_grade", ""),
            "grade_label": _GRADE_LABEL.get(r.get("evidence_grade", ""), r.get("evidence_grade", "")),
            "effect_direction": r.get("effect_direction", ""),
            "human_evidence": r.get("human_evidence", ""),
            "source_url": r.get("source_url", ""),
        })
    return out


def _gaps(dose_audit: dict | None, spec_v2: dict | None) -> dict:
    g: dict = {"missing": [], "by_standard": {}, "v1_completeness": None, "v2_coverage": None}
    if dose_audit:
        g["v1_completeness"] = dose_audit.get("completeness_score")
        g["missing"] = list(dose_audit.get("missing_params") or [])
        g["reproducibility"] = dose_audit.get("reproducibility")
    if spec_v2:
        g["v2_coverage"] = spec_v2.get("v2_coverage")
        g["combined_coverage"] = spec_v2.get("combined_coverage")
        g["missing"] = sorted(set(g["missing"]) | set(spec_v2.get("missing_v2") or []))
        g["by_standard"] = spec_v2.get("missing_by_standard") or {}
    return g


def _dose_section(absolute: dict | None, dose_field: dict | None,
                  vns_result: dict | None) -> dict | None:
    if absolute:
        t = absolute.get("target", {})
        return {
            "kind": "absolute_light",
            "target_energy_density_j_cm3": t.get("energy_density_j_cm3"),
            "interval95_j_cm3": [t.get("energy_density_lower95_j_cm3"),
                                 t.get("energy_density_upper95_j_cm3")],
            "absorption_w_cm3": t.get("absorption_w_cm3"),
            "depth_cm": t.get("depth_cm"),
            "applicability": absolute.get("applicability"),
            "warnings": absolute.get("warnings", []),
        }
    if vns_result:
        w = vns_result.get("therapeutic_window", {})
        s = vns_result.get("charge_safety", {})
        return {
            "kind": "vns_neural",
            "ecap_norm": vns_result.get("ecap_norm"),
            "therapeutic_window_ok": w.get("ok"),
            "target_recruitment": w.get("target_recruitment"),
            "max_side_recruitment": w.get("max_side_recruitment"),
            "charge_density_uc_cm2": s.get("charge_density_uc_cm2"),
            "shannon_k": s.get("shannon_k"),
            "applicability": vns_result.get("applicability"),
            "warnings": vns_result.get("warnings", []),
        }
    if dose_field:
        return {
            "kind": "relative_field",
            "modality": dose_field.get("modality") or dose_field.get("model"),
            "target": dose_field.get("target") or dose_field.get("target_pressure")
            or dose_field.get("target_field_v_m"),
            "warnings": dose_field.get("warnings", []),
            "note": "相对/代理剂量；绝对剂量需表面实测或独立 MC 标定。",
        }
    return None


def build(
    *,
    claim_text: str,
    claim_result: dict,
    evidence_rows: list[dict] | None = None,
    dose_audit: dict | None = None,
    dose_field: dict | None = None,
    absolute: dict | None = None,
    exposure: dict | None = None,
    vns_result: dict | None = None,
    spec_v2: dict | None = None,
    generated_utc: str | None = None,
) -> dict:
    """组装一张 Dose Card（含签名证明，默认开发密钥）。"""
    card = {
        "card_version": CARD_VERSION,
        "generated_utc": generated_utc or datetime.now(timezone.utc).replace(microsecond=0).isoformat(),
        "title": f"Dose Card — {_truncate(claim_text, 80)}",
        "claim": {
            "text": claim_text,
            "verdict": claim_result.get("verdict"),
            "reason": claim_result.get("reason"),
            "falsification": claim_result.get("falsification"),
            "matched_ids": list(claim_result.get("matched_ids") or []),
            "counter_ids": list(claim_result.get("counter_ids") or []),
            "evidence_fingerprint": claim_result.get("evidence_fingerprint"),
        },
        "evidence": {
            "matched": _enrich(list(claim_result.get("matched_ids") or []), evidence_rows),
            "counter": _enrich(list(claim_result.get("counter_ids") or []), evidence_rows),
        },
        "dose": _dose_section(absolute, dose_field, vns_result),
        "exposure": exposure,
        "gaps": _gaps(dose_audit, spec_v2),
        "boundary": BOUNDARY,
    }

    warnings: list[str] = []
    for part in (absolute, vns_result, dose_field):
        if isinstance(part, dict):
            warnings.extend(part.get("warnings") or [])
    card["safety"] = sorted(set(str(w) for w in warnings))

    proof = proof_mod.sign(proof_mod.build_proof(
        card, inputs={"claim": claim_text}, evidence_fingerprint=claim_result.get("evidence_fingerprint")
    ))
    card["verify"] = proof
    return card


def verify_card(card: dict) -> dict:
    """验证一张 Dose Card 的签名与内容哈希。"""
    if not isinstance(card, dict) or "verify" not in card:
        return {"ok": False, "reason": "缺少 verify 块", "signed": False, "secure": False}
    verify = card["verify"]
    body = {k: v for k, v in card.items() if k != "verify"}
    return proof_mod.verify(body, verify)


def _fmt(v) -> str:
    if v is None:
        return "—"
    if isinstance(v, float):
        return f"{v:.6g}"
    return str(v)


def to_markdown(card: dict) -> str:
    c = card
    claim = c["claim"]
    lines = [
        f"# {c['title']}",
        "",
        f"> 生成时间：{c['generated_utc']}　|　卡片版本：{c['card_version']}",
        "",
        "## 1. 宣称与判定",
        "",
        f"**宣称**：{claim['text']}",
        "",
        f"**判定**：`{claim['verdict']}`",
        "",
        f"**依据**：{claim['reason']}",
        "",
        f"**推翻条件**：{claim['falsification']}",
        "",
    ]
    if claim.get("evidence_fingerprint"):
        lines += [f"证据库指纹：`{claim['evidence_fingerprint']}`", ""]

    def _ev_table(title: str, rows: list[dict]):
        if not rows:
            return
        lines.extend([f"## {title}", "", "| ID | 等级 | 终点 | 方向 | 来源 |", "|---|---|---|---|---|"])
        for r in rows:
            lines.append(
                f"| {r.get('id')} | {r.get('grade_label', r.get('grade', ''))} | "
                f"{r.get('endpoint', '')} | {r.get('effect_direction', '')} | "
                f"{r.get('source_url', '')} |"
            )
        lines.append("")

    _ev_table("2. 支持证据", c["evidence"]["matched"])
    _ev_table("3. 反证", c["evidence"]["counter"])

    dose = c.get("dose")
    if dose:
        lines += ["## 4. 剂量", ""]
        if dose["kind"] == "absolute_light":
            lo, hi = dose["interval95_j_cm3"]
            lines += [
                f"- 靶区能量密度：**{_fmt(dose['target_energy_density_j_cm3'])} J/cm³**",
                f"- 95% 区间：{_fmt(lo)} – {_fmt(hi)} J/cm³",
                f"- 吸收功率密度：{_fmt(dose['absorption_w_cm3'])} W/cm³（深度 {_fmt(dose['depth_cm'])} cm）",
            ]
        elif dose["kind"] == "vns_neural":
            lines += [
                f"- 归一化 ECAP：{_fmt(dose['ecap_norm'])}",
                f"- 治疗窗：{'达成' if dose['therapeutic_window_ok'] else '未达成'}",
                f"- 靶纤维招募：{_fmt(dose['target_recruitment'])}；最大副作用招募：{_fmt(dose['max_side_recruitment'])}",
                f"- 电荷密度：{_fmt(dose['charge_density_uc_cm2'])} µC/cm²；Shannon k={_fmt(dose['shannon_k'])}",
            ]
        else:
            lines += [f"- 模态：{_fmt(dose.get('modality'))}", f"- 靶区：{_fmt(dose.get('target'))}"]
        if dose.get("applicability"):
            lines += [f"- 适用域：{dose['applicability']}"]
        lines.append("")

    gaps = c.get("gaps") or {}
    if gaps.get("missing") or gaps.get("by_standard"):
        lines += ["## 5. 报告缺口", ""]
        if gaps.get("v1_completeness") is not None:
            lines.append(f"- v1 四层完整性：{_fmt(gaps['v1_completeness'])}")
        if gaps.get("v2_coverage") is not None:
            lines.append(f"- v2 标准对齐：{_fmt(gaps['v2_coverage'])}")
        if gaps.get("missing"):
            lines.append(f"- 缺失字段：{', '.join(gaps['missing'])}")
        for std, keys in (gaps.get("by_standard") or {}).items():
            lines.append(f"- [{std}] 缺：{', '.join(keys)}")
        lines.append("")

    safety = c.get("safety") or []
    if safety:
        lines += ["## 6. 安全与限制", ""] + [f"- {w}" for w in safety] + [""]

    verify = c.get("verify") or {}
    lines += [
        "## 7. 可验证指纹",
        "",
        f"- payload SHA256：`{verify.get('payload_sha256', '—')}`",
        f"- 签名算法：{verify.get('signature', {}).get('alg', '—')}",
        f"- 内核版本：{verify.get('library_version', '—')}",
        f"- 生成时间：{verify.get('created_utc', '—')}",
        "",
        "> 用 `interface-atlas verify` 或 `proof.verify()` 可离线校验本卡片未被修改。",
        "",
        f"---\n\n{c['boundary']}",
    ]
    return "\n".join(lines)


def to_html(card: dict) -> str:
    c = card
    claim = c["claim"]
    e = html.escape

    def ev_rows(rows: list[dict]) -> str:
        if not rows:
            return '<p class="muted">无</p>'
        trs = []
        for r in rows:
            url = r.get("source_url") or ""
            link = f'<a href="{e(url)}">{e(url)}</a>' if url else "—"
            trs.append(
                f"<tr><td>{e(str(r.get('id', '')))}</td>"
                f"<td>{e(str(r.get('grade', '')))}</td>"
                f"<td>{e(str(r.get('endpoint', '')))}</td>"
                f"<td>{e(str(r.get('effect_direction', '')))}</td><td>{link}</td></tr>"
            )
        return ('<table><thead><tr><th>ID</th><th>等级</th><th>终点</th>'
                '<th>方向</th><th>来源</th></tr></thead><tbody>'
                + "".join(trs) + "</tbody></table>")

    dose = c.get("dose")
    dose_html = ""
    if dose:
        if dose["kind"] == "absolute_light":
            lo, hi = dose["interval95_j_cm3"]
            dose_html = (
                f"<p><b>靶区能量密度</b>：{_fmt(dose['target_energy_density_j_cm3'])} J/cm³ "
                f"<span class='muted'>[95%: {_fmt(lo)} – {_fmt(hi)}]</span></p>"
                f"<p><b>吸收功率密度</b>：{_fmt(dose['absorption_w_cm3'])} W/cm³</p>"
            )
        elif dose["kind"] == "vns_neural":
            dose_html = (
                f"<p><b>归一化 ECAP</b>：{_fmt(dose['ecap_norm'])}　"
                f"<b>治疗窗</b>：{'达成' if dose['therapeutic_window_ok'] else '未达成'}</p>"
                f"<p><b>电荷密度</b>：{_fmt(dose['charge_density_uc_cm2'])} µC/cm²　"
                f"<b>Shannon k</b>：{_fmt(dose['shannon_k'])}</p>"
            )
        else:
            dose_html = f"<p>模态：{e(str(dose.get('modality')))}</p>"
        if dose.get("applicability"):
            dose_html += f"<p class='muted'>适用域：{e(dose['applicability'])}</p>"

    gaps = c.get("gaps") or {}
    gap_items = []
    if gaps.get("v1_completeness") is not None:
        gap_items.append(f"v1 完整性 {_fmt(gaps['v1_completeness'])}")
    if gaps.get("v2_coverage") is not None:
        gap_items.append(f"v2 对齐 {_fmt(gaps['v2_coverage'])}")
    if gaps.get("missing"):
        gap_items.append("缺失：" + ", ".join(gaps["missing"]))
    for std, keys in (gaps.get("by_standard") or {}).items():
        gap_items.append(f"{std}：" + ", ".join(keys))
    gaps_html = ("<ul>" + "".join(f"<li>{e(x)}</li>" for x in gap_items) + "</ul>") if gap_items else '<p class="muted">未提供报告审计</p>'

    safety_html = ("<ul>" + "".join(f"<li>{e(w)}</li>" for w in c.get("safety", [])) + "</ul>") if c.get("safety") else '<p class="muted">无</p>'
    verify = c.get("verify") or {}
    sig = verify.get("signature") or {}

    return f"""<!doctype html>
<html lang="zh-CN"><head><meta charset="utf-8">
<meta name="viewport" content="width=device-width, initial-scale=1">
<title>{e(c['title'])}</title>
<style>
:root{{--ink:#16202a;--muted:#5d6b7a;--line:#dbe3ea;--accent:#0b6b5e;--bg:#f6f8fa}}
*{{box-sizing:border-box}}
body{{margin:0;background:var(--bg);color:var(--ink);font:15px/1.55 -apple-system,"Segoe UI",Roboto,"Noto Sans SC",sans-serif}}
.card{{max-width:900px;margin:28px auto;background:#fff;border:1px solid var(--line);border-radius:14px;overflow:hidden;box-shadow:0 8px 30px rgba(16,32,48,.07)}}
header{{padding:22px 28px;background:linear-gradient(120deg,#0b6b5e,#0f4c5c);color:#fff}}
header h1{{margin:0 0 6px;font-size:21px;line-height:1.25}}
header .meta{{opacity:.85;font-size:12.5px}}
main{{padding:8px 28px 26px}}
section{{padding:16px 0;border-bottom:1px solid var(--line)}}
section:last-child{{border-bottom:none}}
h2{{font-size:13px;letter-spacing:.08em;text-transform:uppercase;color:var(--accent);margin:0 0 10px}}
.verdict{{display:inline-block;padding:4px 10px;border-radius:999px;background:#e7f3ef;color:#0b6b5e;font-weight:700;font-size:12.5px}}
table{{width:100%;border-collapse:collapse;font-size:12.5px}}
th,td{{text-align:left;padding:7px 8px;border-bottom:1px solid var(--line);vertical-align:top}}
th{{color:var(--muted);font-weight:600}}
a{{color:#0b6b5e;word-break:break-all}}
.muted{{color:var(--muted)}}
ul{{margin:6px 0 0;padding-left:20px}}
code{{font-family:ui-monospace,Consolas,monospace;font-size:12px;background:#f1f4f7;padding:2px 5px;border-radius:4px;word-break:break-all}}
.boundary{{margin-top:14px;padding:12px 14px;background:#fbf6e9;border:1px solid #efe0b8;border-radius:10px;font-size:12.5px}}
@media print{{body{{background:#fff}}.card{{box-shadow:none;margin:0;border:none}}}}
</style></head><body>
<div class="card">
<header><h1>{e(c['title'])}</h1>
<div class="meta">生成 {e(c['generated_utc'])} · 卡片版本 {e(c['card_version'])}</div></header>
<main>
<section><h2>宣称与判定</h2>
<p><b>{e(claim['text'])}</b></p>
<p><span class="verdict">{e(str(claim['verdict']))}</span></p>
<p>{e(str(claim['reason']))}</p>
<p class="muted">推翻条件：{e(str(claim['falsification']))}</p></section>
<section><h2>支持证据</h2>{ev_rows(c['evidence']['matched'])}</section>
<section><h2>反证</h2>{ev_rows(c['evidence']['counter'])}</section>
<section><h2>剂量</h2>{dose_html or '<p class="muted">未提供剂量计算</p>'}</section>
<section><h2>报告缺口</h2>{gaps_html}</section>
<section><h2>安全与限制</h2>{safety_html}</section>
<section><h2>可验证指纹</h2>
<p>payload SHA256：<code>{e(str(verify.get('payload_sha256', '—')))}</code></p>
<p class="muted">签名 {e(str(sig.get('alg', '—')))} · 内核 {e(str(verify.get('library_version', '—')))}</p></section>
<div class="boundary">{e(c['boundary'])}</div>
</main></div></body></html>"""
