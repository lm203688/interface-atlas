# interface-atlas

非药物「调用接口层」的两个可计算地基：**A1 接收器能力图谱** + **A2 物理干预证据与剂量图谱**。

核心命题：物理信号本身不认识细胞。所谓「细胞特异性」来自五层外部约束（空间定位、能量沉积、接收器表达、网络拓扑、剂量窗）。本仓库把其中可计算的 **L3 接收器表达** 与 **证据/剂量/副作用** 做成结构化、可审计、可复现的数据与工具。

## 两个模块

| 模块 | 回答什么 | 数据源 | 产物 |
|---|---|---|---|
| A1 `receptors` | 哪些细胞表达哪些物理信号接收器 | Human Protein Atlas v25.1 单细胞 RNA（155 种细胞类型、20162 基因） | 13×155 表达长表、中文热图、阈值敏感性审计 |
| A2 `evidence` | 什么模态、什么剂量、对什么终点、证据多强、副作用是什么 | **103 条证据**（PBM/VNS/tFUS/机械/代谢，全部附一手 DOI/PMID 且逐条核验） | schema v1.2 CSV、查询器、剂量分层审计、内容指纹 |
| `link` | 文献说的细胞，在数据里真有接收器吗 | A1 + A2 交叉核验 + `aliases.csv` | 匹配状态表，匹配不上就标 UNMATCHED，附证据库指纹 |
| `claimcheck` | 一句设备宣称，证据到底支不支持 | A2 证据库 | 四级判定（支持/反驳/超出/无证据）+ 命中证据 ID + 推翻条件 |
| `paramcheck` | 一份参数报告写得够不够资格谈复现 | 物理参数规格（光/电/声/机械） | 五级判定（完整/不足/越界/无证据/部分）+ 硬阈值核对 + 推翻条件 |
| `dosimetry` | 一份剂量报告缺什么、能不能复现、能不能交给计算引擎补算 | **剂量报告规范 v1**（四层剂量本体，光/电/声/机械 + 代谢附录） | completeness_score + 四档可复现性判定 + `schema/dose_report_v1.schema.json` + 字段缺失图谱 |
| `l1_clauses` | 外部怎么逐条引用这份规范 | 由 `dosimetry.DOSE_SPEC` 确定性编译 + 真实证据库出处 | **48 条文 + 5 规则**，稳定 ID + `schema/l1_clauses_v1.json` + `CITING_L1.md` |
| `light_field` | 设备/组织参数 → 靶区真实剂量场（光模态） | P1 扩散近似 + Farrell 1992 偶极子 + 外推边界 | 深度分辨光通量/吸收场、闭式逆设计、可微接口、适用性告警 |
| `mc_light` | 独立金标准校验剂量场、量化代理误差 | 1D 多层 Monte Carlo（numpy 向量化） | Prahl 基准验证、P1 代理误差测量、解剖敏感性实验 |
| `calibration` | 剂量点估计的偏差校正 + 可信区间 | split conformal prediction（三段分离；名义覆盖 1−α + 实测覆盖与 Wilson CI） | 去偏点估计、(1−α) 名义目标区间、实测覆盖率/n/CI/区间分数、反证报告 |
| `ultrasound_field` | 换能器参数 + 颅骨衰减 → 靶区声压剂量（超声模态） | 线性声学降阶代理（聚焦增益 + 分层衰减 + p²/2ρc） | 焦点峰值声压、Isppa、MI、温升粗估、硬阈值核对、闭式逆设计 |
| `us_validation` | 超声剂量场的独立校验（不同实现路径） | 数值 RS 求积 vs 解析闭式 + 量级/线性/阈值同源 | 可证伪验证报告、代理误差如实标注（聚焦增益无闭式→surrogate） |
| `electric_field` | 电流 + 电极 → 靶区电场剂量（电模态） | 四层同心球准静态球谐解析解（Rush-Driscoll 基准） | 靶区 E(V/m)、闭式逆设计、实践窗口 advisory 标注（非监管硬线） |
| `es_validation` | 电场剂量场的独立校验 | 单层球谐矩阵解 vs 级数求和闭式 + 可证伪性质 | 7 项验证门报告、近场截断单列 report、电导率缩放反比性 |
| `anatomy` | 个体化解剖：设备参数到靶区剂量之间缺的那一层 | 头模数据契约 + 内置代理体模 + NIfTI/lead-field 导入适配器 + 群体抽样 | 带 DOI/许可溯源的 HeadModel、CC BY-NC/DUA 商用门禁、可复现群体解剖 |
| `dose_features` | 给 L3 基准供数：剂量场到底该怎么描述 | 三模态多指标抽取 + 真解全指标抽取 | 峰值+衰减+穿透+聚焦性+覆盖向量，逐项标 analytic/proxy/unavailable |
| `field_import` | 外部真解怎么进我们的口径 | SimNIBS NIfTI / k-Wave MAT(HDF5) / 开放 NPZ（可选依赖优雅降级） | `NumericField`（显式单位+各向异性体素）→ 全指标；不猜单位、不复制数据 |
| `l3bench` / `l3_validation` | 剂量-效应公开基准：能不能比、可不可以证伪 | 三层因果断裂 + 4 个一手案例 + 独立验证 | 多指标评测协议（拒绝单一 MAE）、每案带推翻条件、无聚合总分 |
| `spec_v2` | 一份剂量报告是否对齐公开报告标准 | ITRUSST 超声 / WALT PBM / Shannon 电荷等 8 组字段映射 | v1 四层完整性 + v2 标准覆盖率 + 按标准分组的缺失字段 + `schema/dose_report_v2.schema.json` |
| `absolute_dose` | 功率计读数 → 靶区绝对能量密度，误差多大 | 实测表面功率 + P1 扩散近似 + 不确定度预算 | J/cm³ + 95% 区间 + 深度剖面 + 适用域告警（含 P1 对 MC 的系统偏差） |
| `exposure` | 物理剂量 → 细胞暴露，机制上说得通吗 | 光化学 / 光热 / 机械 / 电 / 受体占据五个算子 | 可检验中间量 + 机制假设 ID + 推翻条件（阈值未标定处明确标注） |
| `vns` | 电流/脉宽/电极 → 神经剂量与电荷安全 | Aα/Aβ/Aγ/B/C 纤维阈值 + 对数正态招募 + Shannon 限 | 纤维招募、归一化 ECAP、治疗窗、每相电荷密度、逆向求电流 |
| `proof` | 这份输出有没有被改过 | 规范化 JSON + SHA-256 + HMAC / 可选 Ed25519 | 内容指纹 + 签名 + 离线 `verify()`；只证明完整性，不冒充时间戳/法律证据 |
| `dose_card` | 一次评估能否一页带走并可核验 | 上述模块的组合 | JSON / Markdown / 自包含 HTML，含剂量、证据、缺口、边界与指纹 |

> **v0.4 战略转向**：项目从「证据审计工具」升级为「物理干预剂量学操作系统」的 L1 层。放疗靠 ICRU 报告标准 + DICOM-RT + TPS 成为精确医学；物理干预仍缺这一层。详见 [`DOSE_REPORTING_SPEC.md`](DOSE_REPORTING_SPEC.md) 与项目战略文档。`paramcheck`（判决）与 `dosimetry`（完整性诊断）正交并存，前者不放宽。
>
> **v0.5 L2 落地**：L1 把「T1+T2 齐缺 T3」判为 `reproducible_with_model`——`light_field` 就是这个可计算的 model。承接「设备参数 ≠ 靶区剂量」这一核心难题，用独立 MC（`mc_light`）作金标准、P1 扩散解作可微代理，误差如实量化。详见 [`L2_VALIDATION.md`](L2_VALIDATION.md)。
>
> **v0.6 L2 中阶——从点估计到可信区间**：实测发现 P1 相对 MC 的偏差 `r≈1.15` 是稳定的系统偏差（随机噪声仅 ~2%，无参数曲面可拟合），故用 split conformal 给剂量预测配区间。**名义**覆盖目标 1−α（交换性成立时的有限样本边缘保证）；独立 test n=24 实测 0.667/0.833/0.917（对应 α=0.20/0.10/0.05），Wilson 95% CI 宽，只说明「与名义一致」，不足以确认保证。详见 [`CALIBRATION.md`](CALIBRATION.md)。
>
> **v0.7 L2 扩到超声/tFUS**：把光模态范式迁移到超声——换能器几何 + 颅骨衰减 → 靶区声压/MI/Isppa/温升，MI≤1.9 与温升≤2°C 阈值和 `paramcheck` 单一真源。焦点声压随颅骨厚度 2→8mm 变化 2.37×，定量复现「设备参数 ≠ 靶区剂量」。独立验证用数值 RS 求积交叉核对、把无独立闭式的聚焦增益如实标为 surrogate。详见 [`L2_ULTRASOUND.md`](L2_ULTRASOUND.md)。
>
> **v0.8 L2 三模态统一——电/tES-tDCS**：四层同心球准静态球谐解析解（Rush-Driscoll 1969 标准基准），电流 + 分层电导率 → 靶区电场 E(V/m) + 闭式逆设计。1mA → 皮层 0.20 V/m（文献锚点）；颅骨电导率变异 → 场强差 3.15×（对应 HCP 群体头模 2.1× 个体差异）。**诚实处理**：tES 无 FDA 硬阈值，2mA 只标 advisory 不冒充监管线；同心球无法定义「入脑比例」故不编造该数字。详见 [`L2_ELECTRIC.md`](L2_ELECTRIC.md)。
>
> **v0.9 个体化解剖 + L3 剂量-效应基准**：打通路线图下一步。L2 从解析球推进到个体化层——头模数据契约 + 内置代理体模 + NIfTI/lead-field 导入适配器 + **CC BY-NC/DUA 商用门禁**（不打包受约束数据）。L3 建立**三层因果断裂**框架：Kop 2026 实测 MR-ARFI 位移预测效应而模拟强度不预测、Spivak 2026 剂量递增至 14× FDA 限仍 inconclusive、Ghaempanah 2025 分割管线使聚焦性变 39% 而峰值不变。基准用**多指标拒绝单一 MAE**、每条带推翻条件、拒绝"谁最准"排行榜。详见 [`L3_BENCHMARK.md`](L3_BENCHMARK.md)。

## 安装与快速开始

```bash
pip install -e .                  # 基础：numpy（判定内核本身零第三方依赖）
pip install -e ".[atlas]"        # 受体表达面板 / 热图（pandas + matplotlib）
pip install -e ".[proof]"        # Ed25519 证明签名（cryptography）
pip install -r requirements.txt  # 开发环境（含 pandas/matplotlib/pytest）

# 下载 HPA 单细胞 RNA 表（16.4 MB，不入库）
curl -L -o data/rna_single_cell_type.tsv.zip \
  https://www.proteinatlas.org/download/tsv/rna_single_cell_type.tsv.zip

# A1：重建表达矩阵并审计
python -m interface_atlas.cli receptors --rebuild
python -m interface_atlas.cli receptors --audit
python -m interface_atlas.cli receptors --heatmap data/receptor_heatmap.png

# A2：证据库查询与审计
python -m interface_atlas.cli evidence --init
python -m interface_atlas.cli evidence --audit
python -m interface_atlas.cli evidence --gene CHRNA7 --grade A

# 交叉核验
python -m interface_atlas.cli link

# 宣称-证据判定（v0.2）
python -m interface_atlas.cli claim "红光面板能抗衰老延寿" --markdown
python -m interface_atlas.cli claim "植入式迷走刺激能治疗类风湿关节炎"

# 参数报告预检（v0.3）
python -m interface_atlas.cli paramcheck --modality focused_ultrasound \
  --set frequency=0.5MHz --set mechanical_index=2.4 --set intensity=15W/cm2 \
  --set pulse_duration=0.5ms --set duty_cycle=70% --set temperature_rise=1.2C \
  --cell-type "cortical neurons" --endpoint "motor modulation"
python -m interface_atlas.cli paramcheck --batch   # 批量预检 103 条证据

# 剂量报告完整性审计（v0.4，规范 v1）
python -m interface_atlas.cli doseaudit --modality photobiomodulation \
  --set wavelength=660nm --set power_density=25mW/cm2 --set fluence=6J/cm2 \
  --set exposure_time=240s --set spot_area=1cm2 \
  --set applicator_distance=2cm --set applicator_angle=90deg --set beam_profile=gaussian
python -m interface_atlas.cli doseaudit --batch   # 批量审计：平均完整度 0.114
python -m interface_atlas.cli dosegap             # 重建字段缺失图谱 data/dose_gap_map.json

# L2 剂量场：参数 → 靶区剂量（v0.5，光模态）
python -m interface_atlas.cli dosefield --preset skin_nir --target-depth 0.3
python -m interface_atlas.cli dosefield --preset muscle_nir --target-depth 1.0 --inverse 0.01
python -m interface_atlas.cli mcbench --which all --photons 200000   # 独立验证三件套

# L2 中阶：带覆盖率证据的校准剂量区间（v0.6）
python -m interface_atlas.cli calibrate --preset muscle_nir --target-depth 1.0 --alpha 0.10
python -m interface_atlas.cli calibrate --mu-a 1.5 --mu-sp 75 --target-depth 0.5 --as-json

# L2 超声/tFUS 剂量场（v0.7）
python -m interface_atlas.cli usfield --preset tfus_transcranial --skull skull_thin
python -m interface_atlas.cli usfield --preset tfus_deep --intensity 1.0 --skull-mm 6
python -m interface_atlas.cli usfield --preset tfus_transcranial --inverse 0.5 --skull skull_thin
python -m interface_atlas.cli usbench --which skull   # 颅骨厚度敏感性
python -m interface_atlas.cli usbench --which all     # 独立验证全套

# L2 电/tES-tDCS 剂量场（v0.8）
python -m interface_atlas.cli esfield --preset 4sphere --current 1.0
python -m interface_atlas.cli esfield --inverse 0.3
python -m interface_atlas.cli esbench --which all

# L2 个体化解剖 + L3 剂量-效应基准（v0.9）
python -m interface_atlas.cli headmodel list
python -m interface_atlas.cli headmodel sample --n 100 --seed 42
python -m interface_atlas.cli headmodel license --model ernie_extended_metadata --commercial
python -m interface_atlas.cli dosefeatures light --depth 1.0
python -m interface_atlas.cli dosefeatures ultrasound --skull
python -m interface_atlas.cli l3bench cases
python -m interface_atlas.cli l3bench validate
```

`data/receptor_expression.csv` 与 `data/evidence_matrix.csv` 已随仓库提供，不下载原始 zip 也能查询；`--rebuild` 才需要原始 zip。

## 产品化入口（v1.0）

CLI 之外，同一判定内核有三个等价入口，结果逐字节一致（一致性测试在列）：

| 入口 | 启动方式 | 适用 |
|---|---|---|
| **MCP 服务**（AI 代理） | `python -m interface_atlas.mcp_server` | Claude / Cursor / Kimi 等 MCP 客户端零配置接入 17 个工具 |
| **本地 Web API** | `python -m interface_atlas.webapp --port 7100` | REST 调用（仅绑 127.0.0.1，公网部署请自行加认证与 TLS） |
| **交互站** | 启动 Web API 后浏览器打开 `http://127.0.0.1:7100/` | 六步 Case 工作台（宣称→协议→剂量→暴露→证据→导出 Dose Card）一屏跑通 |

```bash
# 例：自然语言驱动完整旅程（MCP）
python -m interface_atlas.mcp_server   # 在 MCP 客户端中指向该命令

# 例：REST API
curl -s -X POST http://127.0.0.1:7100/api/claim \
  -H "Content-Type: application/json" \
  -d '{"text": "红光面板能抗衰老延寿"}'
```

端点：`/api/claim` `/api/paramcheck` `/api/doseaudit` `/api/dosefield` `/api/evidence` `/api/report` `/api/headmodels` `/api/l3cases` `/api/meta`，v2 的 `/api/spec-v2` `/api/spec-v2/validate` `/api/absolute-dose` `/api/exposure` `/api/operators` `/api/vns` `/api/dosecard` `/api/dosecard.html` `/api/verify` `/api/verify-card`，以及 v2.1 的 `/api/compliance`。每个响应都带证据指纹、库版本与边界声明，可被外部审计。判定内核与 CLI 完全同源，服务层只做搬运与呈现。

## 生产级工程件（v1.1）

| 件 | 文件 | 用途 |
|---|---|---|
| 安全 | [`SECURITY.md`](SECURITY.md) / [`MCP_SECURITY_REVIEW.md`](MCP_SECURITY_REVIEW.md) | 三入口威胁模型、披露政策、17 工具逐项过检（含未做项） |
| 供应链 | [`sbom.json`](sbom.json) / [`agbom.json`](agbom.json) + 生成脚本 | CycloneDX 1.5 + AgBOM-lite v0.1（17 个 MCP 工具指纹钉住），确定性生成，`--check` 入 CI |
| 合规 | [`COMPLIANCE.md`](COMPLIANCE.md) / `interface_atlas/compliance.py` | EU AI Act Art.50 / Art.4 / Art.5 逐条映射 + 机器可核查证据包（自检失败即如实报 fail） |
| 可靠性 | [`benchmarks/baseline.json`](benchmarks/baseline.json) | 最差 P95 4.34 ms（上限 200 ms）、8 类响应 100% 确定性 |
| 发布 | [`RELEASING.md`](RELEASING.md) | tag → 签名 → 发布说明；签名需维护者本人 GPG/sigstore 密钥 |

**诚实边界**：判定内核（claimcheck / paramcheck / dosimetry / 证据查询）零第三方依赖；完整包仅必需 `numpy`（L2 数值引擎），`pandas` / `matplotlib` 降为 `[atlas]` extras（受体面板），`cryptography` 为 `[proof]` extras——SBOM 按 required/optional 如实分列。MCP 已封堵未知参数与 `n`/`limit` 资源耗尽面，但整行请求字节上限、速率限制、输出 schema 声明仍未做（见过检清单）；签名 tag、Zenodo DOI、PyPI 发布尚未完成。

## P1 证据产线（v1.2）

```
LLM 抽取候选 → schema 校验 → 三重去重 → 来源三态核验 → 人审签字 → 维护者合并
```

| 核验态 | 触发条件 | 去向 |
|---|---|---|
| `verified` | DOI/PMID/PMCID 公开 API 命中 | `ready_for_review`（**仍需人工核对原文**） |
| `refuted` | 来源明确 404 | `rejected` |
| `unverified` | 限流（实测 CrossRef 429）/ 离线 / 机构页无公开接口 | `needs_manual_verification` |

```bash
# 先离线查 schema 与去重（不发网络请求）
python -m interface_atlas.cli harvest --input candidates.json --offline
# 在线核验来源，报告写入人审队列
python -m interface_atlas.cli harvest --input candidates.json --save data/harvest_review_queue.json
# 产线独立验证（I/O 替换，零真实请求）
python -m interface_atlas.cli harvest --validate
```

**永不自动入库**：`auto_committed` 恒为 0，机器裁判不能替代人对原文的核对。产线工程已就绪，但证据库仍是 103 条——扩到 300+ 需要真实文献与人工签字，不靠 AI 注水。贡献教程见 [`CONTRIBUTING.md`](CONTRIBUTING.md)，决策边界见 [`GOVERNANCE.md`](GOVERNANCE.md)，公开路线见 [`ROADMAP.md`](ROADMAP.md)。

## L1 条文注册表与外部引用（v1.3）

规范正文若只能被笼统引用，就无法积累"领域依赖度"。本版把 `dosimetry.DOSE_SPEC` 编译成可逐条引用的条文注册表：**48 条条文 + 5 条判定规则**，每条有稳定 ID（以语义字段名为锚，新增字段不使旧 ID 漂移）、真实出处标注与可核对指纹。

```bash
python -m interface_atlas.cli l1clauses --check                              # 核对注册表未与 DOSE_SPEC 脱节
python -m interface_atlas.cli l1clauses --cite IA-L1-PBM-T2-applicator_distance  # 单条引用卡
python -m interface_atlas.cli l1clauses --list                               # 全部条文
```

引用格式、BibTeX、版本冻结与变更规则见 [`CITING_L1.md`](CITING_L1.md)；机器可读注册表见 [`schema/l1_clauses_v1.json`](schema/l1_clauses_v1.json)。**诚实边界**：每条挂的出处仅说明该字段"为何必要"，不代表字段被这些文献验证，更不构成疗效证据。

## 数值真解导入（v1.4，P2）

外部数值场进本包口径的标准化通路：SimNIBS NIfTI / k-Wave MAT(HDF5) / 开放 NPZ → `NumericField` → 真解全指标 → `DoseFeatureVector`。各向异性体素按 `(sx,sy,sz)` 分别处理；穿透/衰减/FWHM 按剖面是否显式选轴分级，不把自动选轴冒充剂量学轴。

```bash
python -m interface_atlas.cli fieldimport npz field.npz --unit V/m --describe
python -m interface_atlas.cli fieldimport simnibs E.nii.gz --unit V/m --axis 2 --as-json
python -m interface_atlas.cli fieldimport kwave p.mat --unit MPa --variable p \
  --scale 1e-6 --voxel 0.1,0.1,0.2 --axis 2 --modality "focused ultrasound"
```

三条铁律：**不猜单位**（`--unit` 必填）、**不复制外部数据**（只读路径、计算后弃数组）、**真解 ≠ 体内剂量**。nibabel / h5py 为可选依赖，未装时给明确降级指引（导出 NPZ 再读），不影响其它入口。格式契约与分级表见 [`FIELD_IMPORT.md`](FIELD_IMPORT.md)。

## v2.0：从「审报告」到「出剂量卡」（产品层）

v1.x 回答的是「这份报告缺什么、能不能复现」。v2.0 把同一内核推进到可交付流程：**协议对齐 → 绝对剂量 → 神经剂量 → 暴露算子 → 一页 Dose Card**。v1 的 `DOSE_SPEC`、48 条 L1 条文、103 条证据与四层判定全部冻结，v2 只增不改（`test_l1_clauses`、注册表字节校验仍在）。

```bash
# 1) 规范 v2：v1 四层完整性 + 公开标准对齐（ITRUSST / WALT / Shannon）
python -m interface_atlas.cli spec-v2 --schema
python -m interface_atlas.cli spec-v2 --file report.json

# 2) 绝对光剂量：功率计读数 → 表面辐照度 → 靶区 J/cm³ + 95% 区间
python -m interface_atlas.cli absolutedose --power 0.5 --area 25 --depth 0.3 \
  --time 600 --tissue skin_red --profile 0.05,0.1,0.3,0.6

# 3) VNS/ECAP 神经剂量：招募、治疗窗、Shannon 电荷安全
python -m interface_atlas.cli vns --current 1.5 --pulse-width 250 --area 0.10 \
  --curve 0.25,0.5,1,1.5,2,3

# 4) 暴露算子：物理剂量 → 细胞暴露（机制假设，非疗效）
python -m interface_atlas.cli exposure --operator receptor \
  --params '{"concentration":10,"kd":10}'

# 5) 一页 Dose Card（Markdown / 自包含 HTML）+ 离线校验
python -m interface_atlas.cli dosecard --input payload.json --out dose-card.md
python -m interface_atlas.cli dosecard --input payload.json --html --out dose-card.html
python -m interface_atlas.cli verify --payload payload.json --proof proof.json
```

**v2 的三条新边界**（写进输出，不只写在文档）：

- **绝对剂量不是实测体内剂量**。它由实测表面功率 + P1 降阶模型推算，95% 区间已包含 P1 对 Monte Carlo 的 15.3% 系统偏差与组织光学参数不确定度；深度过深时主动降级并告警。
- **神经剂量不是刺激处方**。纤维阈值与 ECAP 形状是文献量级近似，输出只用于比较方案与检查电荷安全（Shannon k），不可直接用于人体参数设定。
- **Dose Card 不是监管文件**。`proof` 只证明「这份输出自签发起未被修改」；HMAC 为开发默认，生产验签应配置 Ed25519（`INTERFACE_ATLAS_ED25519_SEED`），公钥分发与时间戳仍需外部流程。

机器可读契约：[`schema/dose_report_v2.schema.json`](schema/dose_report_v2.schema.json)（由 `spec_v2.schema()` 导出，测试逐字段比对防漂移）。产品化说明与部署清单见 [`PRODUCT_V2.md`](PRODUCT_V2.md)。

## 接收器面板（13 个基因）

| 模态 | 基因 | 接收器 |
|---|---|---|
| 光生物调节 | COX4I1 | 细胞色素 c 氧化酶亚基 IV |
| 光/昼夜 | CRY1, CRY2 | 隐花色素 |
| 迷走/胆碱能 | CHRNA7 | α7 烟碱型乙酰胆碱受体 |
| 机械力 | PIEZO1, TRPV4 | 机械敏感离子通道 |
| 热 / 冷 | TRPV1 / TRPM8 | 温度敏感通道 |
| 微生物代谢物 | FFAR2, FFAR3 | GPR43 / GPR41（短链脂肪酸受体） |
| 内源 GLP-1 | GLP1R | GLP-1 受体 |
| 胆汁酸 | GPBAR1, NR1H4 | TGR5 / FXR |

## v0.2：从「能查」到「能判」

v0.2 补上路线图的价值拐点——**ClaimCheck 推断层**。输入一句宣称，输出可追溯、可证伪的判定，不输出恒真的"不可信"裁决。

| 判定 | 触发条件 | 示例 |
|---|---|---|
| `SUPPORTED` 证据支持 | 同模态+同终点+同方向，有 A/B 级人体证据 | 「植入式迷走刺激治疗类风湿关节炎」→ VNS-003 |
| `REFUTED` 证据反驳 | 同模态同终点存在 A/B 级人体「无效应」证据 | 「红光面板抗衰老」→ PBM-009 |
| `EXCEEDED` 证据超出 | 仅机制/动物证据，或宣称终点超出实测范围 | 把胶原合成升级成「抗衰延寿」 |
| `NO_EVIDENCE` 无证据 | 库中无对应记录 | 「特定频率电磁波修复细胞」 |

每条判定都带：命中/反证证据 ID、触发规则、**推翻条件**、边界声明、证据库内容指纹。含「抗衰/延寿」的宣称即使命中胶原等替代终点，也不允许升级为 SUPPORTED——这正是最常见的越界宣称。

同版本另外三项升级：
- **schema v1.1**：A 级证据缺一手来源 = 审计硬失败；剂量分四层（数值/相对/物理参数/缺失），来源未报告的剂量标警告而**不编造**；SHA256 内容指纹保证跨版本可复现。
- **三条 A 级来源闭环**：VNS-003 SetPoint FDA PMA P240039、VNS-004 Schiweck 2024（DOI 10.1016/j.bbi.2023.12.008）、VNS-005 Wolf 2021（DOI 10.1111/psyp.13933）全部补一手链接。顺带更正 VNS-005 研究数：正式发表版 16 项（此前 17 项为预印本数字），结论不变。
- **别名外置 + 可核验率**：`aliases.csv` 每条带 basis 依据，替代硬编码；可核验率 32% → 39.3%（11/28）。剩余 17 条多为患者群体/物理屏障/HPA 无对应细胞分类，**不硬凑**。

## v0.3：证据库扩到 103 条 + ParamCheck

**证据库从 28 条扩到 103 条**，覆盖五类模态：

| 模态 | 条目范围 | 重点 |
|---|---|---|
| PBM 光生物调节 | PBM-001~037 | 双相剂量窗、视网膜安全阈值、动物→人穿透率、口腔黏膜炎 Meta |
| VNS 迷走刺激 | VNS-001~018 | 植入式癫痫/抑郁/RA/克罗恩、耳夹消费级、HRV 反证、副作用 |
| tFUS 聚焦超声 | FUS-001~015 | 神经调控、BBB 开放、MI≤1.9 / 温升≤2°C 硬阈值、颅骨衰减 |
| 机械力 | MECH-001~015 | 成骨/软骨/肌腱/内皮、剪切力数值、过载损伤 |
| 代谢接口 | MET-001~018 | SCFA→L 细胞 GLP-1、胆汁酸 TGR5/FXR、内源 GLP-1 |

**来源纪律**：75 条新增证据的 DOI/PMID **逐条经 CrossRef 与 NCBI eutils 核验为真**，虚构链接零容忍。等级分布 A15/B42/C46；42 条带数值剂量，8 条物理参数，1 条相对剂量；52 条来源本身未报告剂量——**如实标缺失，不编造**。schema 升 v1.2.0；内容指纹 `99b2fdd535ca`。交叉核验 14/103 可对齐（13.6%，新条目多为患者群体/组织/生物标志物，不是细胞类型，**不硬凑**）。

**ParamCheck：参数报告预检**。同一个物理干预，参数写法决定它是可复现报告还是pure宣称：

| 判定 | 触发 | 例子 |
|---|---|---|
| `COMPLETE` | 关键参数齐 + 剂量带数值单位 + 未越界 | 660 nm / 25 mW/cm² / 6 J/cm² / 240 s / 1 cm² |
| `PARTIAL` | 参数齐但有字段缺单位等非致命问题 | 剂量有数字无单位 |
| `INSUFFICIENT` | 关键参数不全或剂量只有相对描述 | 「低剂量红光照射」 |
| `OUT_OF_WINDOW` | 越过公开硬安全阈值 | tFUS MI=2.4（>1.9）、温升 3.5°C（>2°C） |
| `NO_EVIDENCE` | 无任何可核对参数 | 「62–72 Hz 频率修复细胞」 |

判定**依被测报告而变**（改一个参数判定就变，有可证伪测试），带推翻条件；硬阈值越界时任何"有效"叙事都不能抵消风险改判。免责：本地自查线索，非监管/临床结论。

## v0.4：剂量报告规范 v1 —— 从审计工具到生态入口

战略转向：不做更大的证据库，做**物理干预剂量学的那一层**。放疗靠 ICRU 报告标准 + DICOM-RT + 治疗计划系统成为精确医学，物理干预尚缺这一层（PEMF 综述因欠报剂量无法做 meta；VNS 连 "neural dose" 都无共识）。

**核心贡献：四层剂量本体**。设备报的参数 ≠ 靶区真实剂量（PNAS 胸部数字孪生证实同一外部剂量在不同解剖下靶区差数倍）：

| 层 | 内容 | 作用 |
|---|---|---|
| T1 设备参数 | 波长/频率/功率/脉宽/幅度 | 方程输入 |
| T2 界面条件 | 施加器距离/角度、线圈几何、颅骨衰减、电极位置 | 方程边界条件（文献最常漏报） |
| T3 靶区剂量 | 靶区 fluence/声压/电场、组织光学声学参数 | 方程的解 |
| T4 个体化解剖 | 群体值/体模/个体影像 | 可否个体化 |

由此得到四档判定：`not_reproducible`（T1 缺）→ `underdetermined`（T1 齐 T2 缺，方程欠定）→ `reproducible_with_model`（T1+T2 齐，可交 L2 计算引擎求解）→ `reproducible_from_report`（T1/T2/T3 全齐）。**判定依报告逐层变化，有可证伪测试。**

**实测基线**（`dosegap` 生成，103 条）：平均完整度 **0.114**，最高 0.40；99 条 `not_reproducible`、4 条 `underdetermined`、`reproducible_*` **0 条**。缺失最严重的是 T2 界面条件与 T3 靶区剂量——PBM 37 条全不报施加器距离，tFUS 15 条全不报换能器几何/颅骨衰减/靶区声压，85 条主表记录全不报解剖来源。**这不是数据不够，是报告标准缺位的量化证据。**

产物：[`DOSE_REPORTING_SPEC.md`](DOSE_REPORTING_SPEC.md)（人类可读规范）、`schema/dose_report_v1.schema.json`（机器可读，JSON Schema draft 2020-12）、`data/dose_gap_map.json`（实证图谱）。规范是社区草案 v1，非 ICRU/FDA/ISO 官方标准；分数度量完整性，不度量疗效或安全。`paramcheck` 保留原有五级判决不放宽，与本模块正交并存。

## 首批发现（可证伪，非结论）

1. **广布接收器不能宣称细胞特异**：在 ≥1 nCPM 阈值下，COX4I1、CRY1、CRY2、PIEZO1、TRPV1 在超过 80% 的细胞类型中检出。`audit()` 会显式预警。
2. **α7nAChR 的宣称与 RNA 数据有张力**：文献常写「巨噬细胞 α7nAChR 介导抗炎」（A2 记录 VNS-001），但 HPA 中巨噬细胞 CHRNA7 仅 **0.2 nCPM**；最高的是脉络丛上皮细胞（68.9）与肾上腺髓质细胞（54.4）。这可能是 RNA 检测灵敏度、激活状态依赖或蛋白-RNA 不一致，**不等于文献错误**，但足以说明不能把通路叙事当成细胞事实。
3. **SCFA 受体不在肠道独占**：FFAR2 最高表达于中性粒细胞（236.2），肠道内分泌细胞仅排第三（33.1）；「纤维→L 细胞→GLP-1」的叙事只是其中一条通路。
4. **交叉核验可核验率低**：v0.2 时 11/28（39%）；v0.3 扩库后为 14/103（13.6%）——新条目大量是患者群体、组织与生物标志物，本就不是 HPA 细胞类型。工具不硬凑，UNMATCHED 一律标出；低可核验率本身就是「物理干预宣称难以落到具体细胞」的量化证据。

## 统计口径与边界

- `nCPM` 是归一化每百万计数，**只在同一基因内跨细胞类型可比**，不能跨基因比绝对高低。
- 阈值 1 nCPM 是探索性约定，不是生物学真理；`audit()` 报告 0.5/1/5/10/20 五档的阳性细胞数，阈值敏感性完全披露。
- `specificity_tau` 是类 tau 指数 `(Σ max(x−mean,0)) / Σx`，取值 0–1，越大越集中于少数细胞类型。
- RNA ≠ 膜蛋白丰度；免疫受体表达高度依赖激活状态。本图谱是**假设生成器**，不是疗效证据。
- v0.2 曾缺来源的 3 条 A 级记录（VNS-003/004/005）已补一手 DOI/FDA 链接；v0.3 全部 103 条来源均经 CrossRef/NCBI 核验，A 级缺源硬失败仍为审计退出门。
- v0.3 的 52 条缺剂量是「来源本身未报告」，不是遗漏；ParamCheck 会把这类报告判为 INSUFFICIENT/NO_EVIDENCE 而非编造数值。

## 证据等级

| 等级 | 含义 |
|---|---|
| A | 系统评价/Meta、监管批准、大型队列一致结果 |
| B | 单项 RCT 或中等确定性系统评价 |
| C | 动物/体外机制清楚，人体终点不可靠 |
| D | 概念、假说或营销宣称 |

## 测试

```bash
PYTHONPATH=. python -m pytest tests -q
```

## 许可与引用

代码 MIT。HPA 数据为 **CC BY 4.0**，允许研究与商业使用但须署名（2026-11-16 核实原文）。
使用本仓库的 A1 数据须引用：Karlsson M et al., *A single-cell type transcriptomics map of human tissues*, Sci Adv (2021), DOI 10.1126/sciadv.abh2169，并注明 HPA v25.1 与下载 URL。

本仓库不构成医疗建议。
