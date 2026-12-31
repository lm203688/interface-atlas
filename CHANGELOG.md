# CHANGELOG

遵循 [Keep a Changelog](https://keepachangelog.com/zh-CN/1.1.0/) 与语义化版本。

## [2.2.0] - 2026-12-31

诚实性修订：修掉 12-07 全面提升报告点名的两条「对外表述过头」硬伤。**判定内核、剂量场数值、
103 条证据、48 条 L1 条文零改动**（只补统计量与措辞）。

### 修复

- **校准覆盖口径不再无条件写「≥1−α」**（`calibration.py` / `CALIBRATION.md` / README）：
  - 新增 `wilson_ci()`（二项 Wilson 95% CI）与 `interval_score()`（Winkler 区间分数，对数残差空间）；
  - `data/calibration_report.json` 升 v1.1，新增 `coverage_detail_by_alpha`：
    α=0.20 / 0.10 / 0.05 实测 0.667 / 0.833 / 0.917（n=24），
    Wilson 95% CI [0.467, 0.820] / [0.642, 0.933] / [0.742, 0.977]，
    平均区间分数 0.0445 / 0.0511 / 0.0552；从已有 r_test 重算，未重跑 MC；
  - `calibrated_interval()` 增加 `coverage_n_test` / `coverage_wilson_ci_95` /
    `coverage_nominal_in_ci` / `mean_interval_score_log` / `ratio_interval_width`；
    `coverage_statement` 改为「名义目标 + 实测 + n + Wilson CI + 名义值落在 CI 内只是一致、
    n=24 不足以确认保证」。
- **解剖敏感性 3069× 不再作单一常数头条**（`mc_light.anatomy_sensitivity` / `L2_VALIDATION.md` /
  `data/l2_validation_report.json`）：该值来自靶区@6mm、0mm 脂肪组 2.5e-7 的近零分母。
  改为输出**深度分辨曲线族** `depth_resolved`（2/4/6/8 mm 的跨解剖比值 1.1× / 31× / 3069× / 4600×）
  + `target_definition`（bin 宽 0.167mm、边界条件）+ `fragility_note`；定性结论
  （同参数不同解剖可跨数量级）不变。

### 测试

新增 4 项校准覆盖证据测试（Wilson CI 宽度、区间分数惩罚、报告字段、不越界承诺）
+ 解剖敏感性深度分辨断言；**269 → 273 passed**。

## [2.1.0] - 2026-12-16

前沿安全/合规融合：Agent 级物料清单（AgBOM）钉住 + EU AI Act 证据包从静态文档升级为机器可核查。
**判定内核零改动**：claimcheck / paramcheck / dosimetry / 103 条证据 / 48 条 L1 条文与注册表字节不变。

### 新增

- **AgBOM-lite v0.1**（`agbom.json` + `scripts/generate_agbom.py`）：对 17 个 MCP 工具的
  description / inputSchema 做 SHA-256 指纹钉住，含 agent 部署属性（networkEgress / filesystemWrite 均为 false）、
  数据源指纹（103 条证据 + L1 条文 pinnedRef）与策略声明；确定性生成，`--check` 已入 CI。
  对齐 NSA MCP 安全指南的工具清单钉住建议、CycloneDX ASBOM 提案与 OWASP AgBOM 方向。
- **可执行合规证据包**（`compliance.py`）：COMPLIANCE.md 的 7 条 EU AI Act 静态映射 +
  7 条可执行自检（meta 完整性、边界措辞、17 个 schema 闭合、工具描述边界声明、AgBOM / SBOM 指纹钉住）；
  三入口同步：CLI `compliance`、REST `GET /api/compliance`、MCP `compliance_pack`（第 17 个工具）。
  自检失败即如实报 fail，不以文档措辞粉饰。

### 修复

- `test_verify_cli_detects_tamper` 输出串包导致 JSON 解析 "Extra data"；
- `MCP_SECURITY_REVIEW.md` §2 六行乱码，按 `mcp_server.py` 真实描述重写；
- `evidence_query` 工具描述补齐边界语句（仅检索已有证据，不生成新证据、不联网补库）。

测试 252 → **269 passed**。

## [2.0.0] - 2026-12-07

产品化交付层：把 v1.x 的「报告审计 + 剂量场」推进到「协议对齐 → 绝对剂量 → 神经剂量 → 可验证 Dose Card」。
**冻结项零改动**：`dosimetry.DOSE_SPEC`、48 条 L1 条文、103 条证据、四层判定与 v1 注册表字节。

### 新增

- **规范 v2**（`spec_v2.py`）：8 组公开标准字段映射（ITRUSST 超声、WALT PBM、Shannon 电荷等），
  在 v1 四层完整性之上给出 `v2_coverage`、`combined_coverage` 与**按标准分组的缺失字段**；
  未知模态 fail-closed。导出 `schema/dose_report_v2.schema.json`，测试逐字段比对防漂移。
- **绝对光剂量**（`absolute_dose.py`）：实测功率 + 光斑 + 距离/发散角 + 组织预设 + 靶区深度 →
  表面辐照度、靶区吸收功率密度、J/cm³、95% 区间、深度剖面与不确定度预算；
  显式计入 P1 对 MC 的 15.3% 系统偏差；设定功率而非实测功率时降级并告警。
- **暴露算子**（`exposure.py`）：光化学（光子吸收/作用谱）、光热（温升/CEM43）、机械（PIEZO1/TRPV4 Hill）、
  电（膜极化/激活概率）、受体占据（Hill）五个可检验算子，输出机制假设、证据 ID 与推翻条件。
- **VNS/ECAP 神经剂量**（`vns.py`）：Aα/Aβ/Aγ/B/C 纤维 Weiss/Lapicque 阈值、对数正态招募、
  归一化 ECAP、Shannon 电荷安全、治疗窗判定与目标招募逆向求电流。
- **可验证输出**（`proof.py`）：规范化 JSON + SHA-256；默认 HMAC-SHA256，配置
  `INTERFACE_ATLAS_ED25519_SEED` 时使用 Ed25519；`verify()` 可离线检出篡改。
- **Dose Card**（`dose_card.py`）：一次评估压缩为一页——宣称判定、支持/反证、剂量、缺口、安全限制、
  指纹；输出 JSON / Markdown / 自包含可打印 HTML。
- **三入口同步**：CLI `spec-v2` / `absolutedose` / `exposure` / `vns` / `dosecard` / `verify`；
  REST `/api/spec-v2`、`/api/spec-v2/validate`、`/api/absolute-dose`、`/api/exposure`、`/api/operators`、
  `/api/vns`、`/api/dosecard`、`/api/dosecard.html`、`/api/verify`、`/api/verify-card`；
  MCP 由 10 个工具扩到 16 个（新增 `spec_v2_validate` / `absolute_dose` / `exposure_operator` /
  `vns_neural_dose` / `dose_card` / `verify_proof`）。
- **Case 工作台**（`web/index.html` 重写）：六步导航、协议字段动态表单、深度-剂量 SVG 与 95% 带、
  纤维招募条、ECAP 曲线表、Dose Card 导出与离线校验；零前端依赖、可离线打开 API 页面。
- **资源定位与打包**（`paths.py` + `pyproject.toml`）：源码树、可编辑安装、wheel 共享目录
  （`share/interface-atlas/`）与环境变量 `INTERFACE_ATLAS_HOME` 四级解析；
  wheel 打包 data/schema/web（不含 16 MB HPA 原始 zip）；版本升 `2.0.0`。
  依赖分层：`numpy` 必需；`pandas/matplotlib` 降为 `[atlas]` extras，`cryptography` 为 `[proof]`，
  另设 `[test]/[dev]/[all]`；CLI 对受体面板/交叉核验改为延迟导入，未装 extras 时给安装提示而不是崩溃。
- **测试**：新增 v2 产品层、服务层与 Web 端点测试；全量 **252 passed**。

### 诚实边界

- 绝对剂量是降阶模型输出，不是体内实测，未做体模标定；组织光学预设必须被实测/反演值替换。
- 神经剂量阈值与 ECAP 为文献量级近似，不是临床刺激处方；Shannon 限只覆盖电荷密度一个安全面。
- Dose Card 与 `proof` 只证明输出完整性，不构成医疗建议、监管结论、时间戳或法律证据。
- 签名 tag、Zenodo DOI、PyPI 发布、真实临床/湿实验验证仍需维护者账号或外部合作，未在本版完成。

### 修复

- **证明跨语言验签**：`proof.canonical_json()` 归一 `1.0 → 1`、`-0.0 → 0`。此前 Python 输出经
  JavaScript 等 JSON 解析器往返后（`1.0` 变 `1`）会被误判为「内容已被修改」，浏览器内 Dose Card
  验签必失败；新增回归测试并已用真实浏览器端到端复验。
- `spec_v2.schema()` 的 `x-tier-weights` 键统一为字符串，保证 JSON 往返与静态 schema 字节一致。
- SBOM 生成器与测试显式使用 UTF-8 子进程解码，消除 Windows GBK 环境噪声；SBOM 按
  required/optional 分列并覆盖 extras。
- CLI 读取用户 JSON 支持 UTF-8 BOM（`utf-8-sig`），Windows PowerShell 生成的报告不再解析失败。

## [1.4.0] - 2026-11-23

P2 数值场完整通路：外部真解可读 + 全指标。**判定内核、103 条证据、L1 条文内容零改动**。

### 新增

- **真解导入层**（`interface_atlas/field_import.py`）：开放 NPZ 契约（零新增依赖）、
  SimNIBS NIfTI（nibabel 可选）、k-Wave MAT v5（scipy.io）/ v7.3（h5py 可选）、内存数组，
  统一成 `NumericField`（显式单位 + 各向异性体素 + 来源 provenance）。三条铁律：
  **不猜单位**（`field_unit` 必填）、**不复制外部数据**（只读路径、计算后弃数组）、
  **真解 ≠ 体内剂量**（告警保留）。依赖缺失时给明确降级指引，不影响其余入口。
- **全指标抽取器**（`dose_features.from_numeric_field_full`）：从真解算峰值 + 多分位覆盖体积
  + 聚焦性体积分（各向异性 `sx·sy·sz`）+ 穿透深度 + 轴向衰减 + FWHM，按轴诚实分级——
  显式 `axis` 的剖面指标标 `analytic`，自动选轴标 `proxy`，无交点标 `unavailable`。
  新增 `DoseFeatureVector.coverage_volumes_cm3`，不再占用深度字段语义。
- **CLI** `fieldimport --simnibs/--kwave/--npz --unit --describe --axis --as-json`；
  文档 `FIELD_IMPORT.md`（格式契约 + 三条铁律 + 分级表）。

### 为什么（外部事实触发）

ROADMAP P2"数值场完整通路：电场/热场真解导入 → DoseFeatureVector 全指标，SimNIBS / k-Wave 输出可读"。
此前 `from_numeric_field` 只是 ndarray 钩子，外部需自己猜体素与单位——接入口太原始，
直接阻碍外部采用本包口径（北极星"领域依赖度"）。

## [1.3.0] - 2026-11-21

L1 规范外部引用冲刺：把规范编译成可逐条引用、可版本冻结、可机器核对的条文注册表。**判定内核与 103 条证据零改动**。

### 新增

- **可引用条文注册表**（`interface_atlas/l1_clauses.py` + `schema/l1_clauses_v1.json`）：
  以 `dosimetry.DOSE_SPEC` 为唯一权威源，确定性编译出 **48 条条文 + 5 条判定规则**。
  条文 ID 用语义字段名（`IA-L1-PBM-T2-applicator_distance`）而非序号——新增字段不使已发布 ID 漂移。
  每条挂真实证据库出处（标注 pmc/doi/institutional 三态），并明确"出处仅说明字段为何必要，
  不代表字段被验证，不构成疗效证据"的诚实边界。
- **引用指南** `CITING_L1.md`：整份规范与单条条文的引用格式、BibTeX、版本冻结与变更规则、
  ID 稳定性承诺、版本锚点（commit SHA）。
- **CLI** `l1clauses --list/--cite ID/--check/--save`；`--check` 逐字节核对注册表未与权威源脱节。

### 为什么（外部事实触发）

ROADMAP P1"L1 规范外部引用冲刺"要求"每个接口一段规范条文 + 出处，可被外部引用"。
此前规范只有散文正文、无稳定条文编号，无法被逐条引用，直接卡住北极星指标"领域依赖度"。

## [1.2.0] - 2026-11-21

P1 启动：证据产线 + 治理件。**判定内核与既有 103 条证据零改动**。

### 新增

- **证据产线**（`interface_atlas/harvest.py`）：LLM 候选 → 确定性机器裁判。字段/枚举 schema 校验、
  三重去重（ID / 来源 URL / 模态+终点+细胞类型）、来源三态核验
  （`verified` / `refuted` / `unverified`）、SHA-256 内容指纹、人审队列落盘。
  **永不自动入库**，`auto_committed` 恒为 0。
- **三态设计的一手依据**：实测 CrossRef API 返回 429 限流、NCBI eutils 可达（1.14 s）。
  因此限流/离线/不支持来源一律标 `unverified`，不判伪也不冒充通过；
  只有明确 404 才进 `rejected`。
- **产线独立验证**（`harvest_validation.py` + `data/harvest_validation_report.json`）：
  用字符串切片实现交叉核对正则解析器、指纹抗篡改、证据库字节不变检验、
  替换 I/O 层注入 200/404/429/error 验证三态——零真实网络请求。
- **治理三件套**：`GOVERNANCE.md`（决策分级：AI 自主 vs 本人密钥/资金/法律；证据入库五道门）、
  `ROADMAP.md`（公开版本路线 + 非目标）、`CONTRIBUTING.md`（外部贡献者 30 分钟提交第一条证据教程）。
- **CLI** `harvest --input/--offline/--save/--validate`；测试 11 项。

### 明确未做

- 证据库仍为 103 条。**300+ 条扩库需真实文献与人工签字，AI 不编造**——产线就绪不等于产线已跑满。
- Zenodo DOI、PyPI 发布决策未做（需本人账号或拍板）。L1 外部引用冲刺已于 1.3.0 完成。

## [1.1.0] - 2026-11-20

按《生产级提升与前沿提升建议报告》P0 六项落地：工程外壳硬化，**判定内核零改动**。

### 新增

- **安全件**：`SECURITY.md`（威胁模型：CLI/MCP/Web 三入口攻击面 + 数据分类 + 供应链现状）；
  `MCP_SECURITY_REVIEW.md`（10 个工具逐项对照 NSA 指南与 OWASP MCP Top 10 检查单，含 4 项如实标注"未做"）。
- **供应链件**：`scripts/generate_sbom.py` + `sbom.json`（CycloneDX 1.5，确定性生成）。
  **纠正报告措辞**：判定内核与三入口零第三方依赖，但完整包声明 numpy/pandas/matplotlib 三个直接依赖，SBOM 如实列出，不谎称整包零依赖。
- **合规件**：`COMPLIANCE.md`（EU AI Act Art.50 透明度 / Art.4 素养 / Art.5 禁止性规定的逐条工程映射，
  附可出示证据包；明确非法律意见、时间线需法务核对）。
- **可靠性件**：`benchmarks/latency.py` + `baseline.json`（实测最差 P95 4.34ms，上限 200ms；
  8 类响应 100% 确定性），CI 新增 SBOM 一致性与 SLO 基准两步。
- **注入边界**：`service.py` 统一夹取 `n ≤ 1000`、`limit ≤ 500`、文本 ≤ 4000 字符，
  CLI/MCP/Web 三入口同时生效；MCP 10 个 schema 全部 `additionalProperties: false`，
  服务端真正拒绝未知键（不只是文档声明）。
- **发布流程**：`RELEASING.md`（tag → 签名 → 发布说明；**签名需本人 GPG/sigstore 密钥，AI 不代持**）。
- **测试 +16 项**：SBOM/依赖漂移、输入边界、schema 闭合、三入口同源、确定性、文档存在性，累计 172 passed。

### 未做（如实）

- 签名 tag、Zenodo DOI、PyPI 发布（前两项需本人账号/密钥；PyPI 属 P1 决策）。
- MCP 整行请求字节上限、速率限制、输出 schema 声明、会话审计日志（见 MCP 过检清单）。

## [1.0.0] - 2026-11-19

产品级发布：内核不变，新增三个对外入口与一套工程信誉件。全部判定逻辑与 v0.9.0 完全同源。

### 新增

- **MCP 服务**（`interface_atlas/mcp_server.py`）：10 个 MCP 工具（claim_check / paramcheck /
  dose_audit / dose_field / evidence_query / headmodel_list / headmodel_sample /
  headmodel_license / l3_cases / atlas_report），stdio JSON-RPC、零依赖，
  供 AI 代理直接调用；每个工具输出自带证据指纹、库版本与边界声明。
- **Web 服务**（`interface_atlas/webapp.py`）：纯标准库 REST API（`/api/claim`、
  `/api/paramcheck`、`/api/doseaudit`、`/api/dosefield`、`/api/evidence`、
  `/api/report`、`/api/headmodels`、`/api/l3cases`、`/api/meta`），仅绑定 127.0.0.1。
- **交互站**（`web/index.html`）：五步评估旅程（宣称→证据→参数→剂量→基准）一屏跑通。
- **共享服务层**（`interface_atlas/service.py`）：CLI / API / MCP 三入口的统一内核门面，
  保证结果逐字节一致。
- **工程信誉件**：GitHub Actions（3.11–3.14 × Ubuntu/Windows 矩阵 + 凭证扫描）、
  CITATION.cff、本 CHANGELOG。
- **测试 27 项**：test_service（11）/ test_mcp（10）/ test_webapp（10，部分重叠计数），
  含三入口同源性、防恒真（判定随输入变化）、fail-closed 许可门禁、
  stdio 端到端会话等可证伪断言。

### 不变

- 判定内核（claimcheck / paramcheck / dosimetry / 三模态剂量场 / L3 基准）零改动。
- 五条质量门禁（可证伪 / 可复现 / 不编造 / 许可闭环 / 边界声明）原样保留。

### 边界

- MCP / Web 层只做搬运与呈现，不构成医疗建议；剂量学输出仍为科研降阶模型。
