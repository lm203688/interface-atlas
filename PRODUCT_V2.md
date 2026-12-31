# PRODUCT_V2 — 可交付的物理干预剂量工作台

> 版本：2.2.0（2026-12-31）  
> 定位：物理干预的**剂量报告规范 + 降阶剂量计算 + 可验证交付物**。  
> 不是医疗器械软件，不是临床决策系统，不提供疗效承诺。

## 1. 这一版解决什么问题

v1.x 已经能回答：

- 一句宣称有没有证据、证据多强、什么条件下会被推翻；
- 一份剂量报告缺哪些字段、能不能复现；
- 给定设备与组织参数，靶区相对剂量场长什么样。

但真实使用者（科研人员、设备评估者、合规研究者）仍要自己拼：

1. 报告是否符合**公开报告标准**（而不只是本项目的 v1 规范）；
2. 功率计读数是 0.5 W 时，靶区到底是多少 **J/cm³**，误差多大；
3. VNS 的电流/脉宽换算成**纤维招募与电荷安全**是多少；
4. 这些数字如何变成一份**可以发给别人、还能被验证没被改过**的交付物。

v2.0 把这条链路做成产品：**协议对齐 → 绝对剂量 / 神经剂量 → 暴露算子 → 一页 Dose Card**。四个入口（CLI / REST / MCP / Web）共享同一个内核。

## 2. 五分钟跑通

### 2.1 安装

```bash
pip install -e .                 # 基础：numpy（判定内核零第三方依赖）
pip install -e ".[atlas]"        # 追加受体面板 / 热图（pandas + matplotlib）
pip install -e ".[proof]"        # 追加 Ed25519 签名（cryptography）
pip install -e ".[dev]"          # 测试 + 构建
```

> L2 数值引擎需要 `numpy`；`pandas/matplotlib` 已降为 `[atlas]` extras，不装也能跑宣称、协议、绝对剂量、VNS、Dose Card 与 Web 工作台（受体面板与热图除外，CLI 会给明确安装提示）。

### 2.2 CLI：从报告到 Dose Card

```bash
# 1) 校验一份报告（v1 四层 + v2 标准对齐）
python -m interface_atlas.cli spec-v2 --file report.json

# 2) 绝对光剂量（含 95% 区间与深度剖面）
python -m interface_atlas.cli absolutedose \
  --power 0.5 --area 25 --depth 0.3 --time 600 \
  --tissue skin_red --profile 0.05,0.1,0.3,0.6

# 3) VNS 神经剂量（含 ECAP 曲线）
python -m interface_atlas.cli vns \
  --current 1.5 --pulse-width 250 --area 0.10 \
  --curve 0.25,0.5,1,1.5,2,3

# 4) 暴露算子（机制假设）
python -m interface_atlas.cli exposure --operator photothermal \
  --params '{"absorption_w_cm3":0.2,"exposure_time_s":600}'

# 5) 组合成 Dose Card
python -m interface_atlas.cli dosecard --input payload.json --out dose-card.md
python -m interface_atlas.cli dosecard --input payload.json --html --out dose-card.html
```

`payload.json` 形状：

```json
{
  "text": "红光面板能抗衰老",
  "report": {"id": "case-001", "modality": "photobiomodulation", "wavelength": "660nm"},
  "absolute": {"power_w": 0.5, "beam_area_cm2": 25, "depth_cm": 0.3,
               "exposure_time_s": 600, "tissue": "skin_red"},
  "vns": {"current_ma": 1.5, "pulse_width_us": 250, "electrode_area_cm2": 0.10},
  "exposure": {"operator": "receptor", "params": {"concentration": 10, "kd": 10}}
}
```

没有提供的模块会被省略，不会补零或编造。

### 2.3 Web 工作台

```bash
python -m interface_atlas.webapp --port 7100
# 浏览器打开 http://127.0.0.1:7100/
```

六步 Case 工作台：

1. **宣称判定**：四级判定 + 命中/反证 ID + 推翻条件；
2. **协议校验**：动态字段表 + v1/v2 覆盖率 + 按标准分组缺口；
3. **剂量计算**：绝对光剂量（深度-剂量 SVG + 95% 带）与 VNS（招募条 + ECAP 表）；
4. **暴露算子**：五算子动态表单；
5. **证据检索**：按模态/等级/关键词过滤；
6. **导出 Dose Card**：Markdown / HTML 下载与离线验签。

页面零前端依赖、不加载外部 CDN，适合离线演示与内网部署。

### 2.4 MCP / REST

MCP 工具（17 个）：

`claim_check` `paramcheck` `dose_audit` `dose_field` `evidence_query`
`headmodel_list` `headmodel_sample` `headmodel_license` `l3_cases` `atlas_report`
`spec_v2_validate` `absolute_dose` `exposure_operator` `vns_neural_dose` `dose_card` `verify_proof`
`compliance_pack`

REST 新增端点：

| 方法 | 路径 | 作用 |
|---|---|---|
| GET | `/api/spec-v2` | 导出 v2 JSON Schema |
| POST | `/api/spec-v2/validate` | 报告标准对齐校验 |
| POST | `/api/absolute-dose` | 绝对光剂量 + 95% 区间 |
| POST | `/api/exposure` | 暴露算子 |
| GET | `/api/operators` | 算子目录 |
| POST | `/api/vns` | VNS 神经剂量 + ECAP 曲线 |
| POST | `/api/dosecard` | 生成 Dose Card（JSON + Markdown） |
| POST | `/api/dosecard.html` | 自包含 HTML |
| POST | `/api/verify` | 验证任意 payload + proof |
| POST | `/api/verify-card` | 验证 Dose Card |
| GET | `/api/compliance` | 机器可核查合规证据包（v2.1） |

## 3. 交付物契约

### 3.1 剂量报告 v2

`schema/dose_report_v2.schema.json` 由 `spec_v2.schema()` 生成，测试会逐字段比对，代码与静态 schema 不允许漂移。

v2 字段按标准分组，典型包括：

- **PBM / WALT**：`pulse_width` `duty_cycle` `treatment_frequency` `sessions_total`
  `cumulative_fluence` `light_source_type` `spectral_bandwidth` `measured_power`
  `point_count` `treatment_area`；
- **tFUS / ITRUSST**：`free_field_pressure` `in_situ_pressure` `derating_method`
  `transducer_geometry` `skull_attenuation` `focal_dimensions` `thermal_index`；
- **VNS / Shannon**：`charge_per_phase` `charge_density` `electrode_area`
  `pulse_polarity` `fiber_selectivity` `ecap_definition`。

校验结果包含：

```json
{
  "ok": false,
  "v1_audit": {"completeness_score": 0.31, "reproducibility": "not_reproducible"},
  "v2_coverage": 0.42,
  "combined_coverage": 0.37,
  "missing_v2": ["measured_power", "cumulative_fluence"],
  "missing_by_standard": {"WALT-PBM-2026": ["measured_power", "cumulative_fluence"]},
  "boundary": "..."
}
```

`ok=false` 只表示**报告字段不足**，不表示干预无效。

### 3.2 Dose Card

一张卡包含七块：

1. 宣称与四级判定（含推翻条件）；
2. 支持证据（等级、终点、方向、来源）；
3. 反证；
4. 剂量（绝对光 / VNS / 相对场，按实际提供）；
5. 报告缺口（v1 完整性、v2 覆盖率、按标准缺失）；
6. 安全与限制；
7. 可验证指纹（payload SHA256、签名算法、内核版本、生成时间）。

**边界固定写在卡片里**：剂量为降阶模型输出，证据等级不等于疗效，缺失字段不等于无效，不构成医疗建议/监管结论/投资建议。

### 3.3 证明与验签

```python
from interface_atlas import proof

doc = proof.prove({"claim": "..."})
proof.verify({"claim": "..."}, doc)   # {"ok": True, ...}
```

- 默认 HMAC-SHA256，开发密钥为 `dev-insecure-key-change-me`，输出 `secure=false`；
- 生产配置 `INTERFACE_ATLAS_PROOF_KEY`（高熵密钥）或 `INTERFACE_ATLAS_ED25519_SEED`（64 hex）；
- Ed25519 需要 `cryptography`；配置种子但未安装会明确报错，不静默降级；
- 证明只覆盖「内容未被修改 + 绑定内核/证据版本」，**不提供可信时间戳、身份认证或第三方审计**。

生产建议：

```bash
set INTERFACE_ATLAS_ED25519_SEED=<64 hex seed>
set INTERFACE_ATLAS_PROOF_KEY=<random 32+ bytes>
python -m interface_atlas.cli dosecard --input payload.json --out card.md
```

公钥随卡片输出（`signature.public_key`），验签方不需要共享私钥。

## 4. 架构与兼容性

```
                    ┌────────────── CLI ──────────────┐
宣称 / 报告 / 参数 → │              service.py          │ → JSON / Markdown / HTML
                    │  (三入口共享的唯一判定内核)      │
                    └──────┬───────────────┬──────────┘
                           │               │
                     webapp.py         mcp_server.py
                           │               │
                     web/index.html    MCP 客户端

v1 冻结层：dosimetry.DOSE_SPEC · 48 条 L1 条文 · 103 条证据 · 四层判定
v2 增量层：spec_v2 · absolute_dose · exposure · vns · proof · dose_card
v2.1 增量层：compliance（可执行证据包）· AgBOM 工具指纹钉住
```

- v1 的 `DOSE_SPEC` 与注册表逐字节不变；`l1_clauses.PINNED_REF` 仍为 `v1.4.0`；
- 新模块只读 v1 数据，不修改证据库与判定规则；
- 所有新端点走 `service._wrap()`，统一带 `library_version`、证据指纹与边界声明；
- 资源路径由 `paths.py` 解析，支持源码树、`pip install -e .`、wheel 共享目录与 `INTERFACE_ATLAS_HOME`。

## 5. 质量门

当前全量测试：**269 passed**。v2 新增测试覆盖：

- `spec_v2`：完整报告通过、缺失按标准分组、未知模态 fail-closed、schema 与静态文件一致；
- `absolute_dose`：表面辐照度、距离扩展、95% 区间、深度剖面单调、非法输入、设定功率降级；
- `exposure`：五算子单位与单调性、Hill 半占据、未知算子/多余参数拒绝；
- `vns`：招募随电流上升、阈值随脉宽下降、Shannon 电荷一致、逆向求解命中目标、ECAP 曲线；
- `proof`：规范化 JSON、HMAC 往返与篡改检出、Ed25519（安装时）；
- `dose_card`：JSON/Markdown/HTML、篡改后验签失败、VNS 卡片；
- 服务层与 Web：新端点、参数边界、Dose Card 验签；
- v2.1：`compliance` 证据包 7 项自检三态（pass/fail/skip）与三入口一致性、AgBOM 确定性生成与零漂移钉住、17 工具枚举。

## 6. 明确未完成（不要误读为已交付）

| 事项 | 状态 | 阻塞原因 |
|---|---|---|
| 真实临床/湿实验验证 | 未做 | 需伦理审批、设备与受试者 |
| 体模标定绝对剂量 | 未做 | 需实测光学参数与独立 MC/FEM |
| DOI / PyPI 正式发布 | 未做 | 需维护者账号与发布流程 |
| 签名 tag / 供应链证明 | 未做 | 需维护者 GPG/sigstore 密钥 |
| 多用户认证 / TLS / 速率限制 | 未做 | Web 仅设计为 `127.0.0.1` 本地工具 |
| 证据库扩容到 300+ | 未做 | 需真实文献与人工签字，拒绝 AI 注水 |

## 7. 适用与不适用

**适用**：

- 科研方案对比：同一宣称下，不同报告完整度/剂量/电荷安全的并排评估；
- 设备评估：把厂商参数换算到靶区量级，并显式暴露不确定度；
- 教学与评审：用可证伪判定和缺口清单讨论「证据够不够」；
- Agent 工具链：需要可离线验证输出的剂量计算工具。

**不适用**：

- 临床处方、患者个体化治疗决策；
- 监管提交（本规范是社区草案，不是 ICRU/FDA/ISO 标准）；
- 任何形式的疗效承诺或投资建议。
