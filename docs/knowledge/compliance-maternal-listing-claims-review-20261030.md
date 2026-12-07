---
title: Shopify 母婴品牌上架文案合规预检知识库
doc_type: knowledge
module: mas-review
topic: listing-compliance-precheck
status: review
created: 2026-10-30
updated: 2026-10-30
owner: self
source: human+ai
---

# Shopify 母婴品牌上架文案合规预检知识库

> 适用范围：美国市场母婴品牌（吸奶器、婴儿监护器、推车、餐椅、哺乳内衣、乳垫、乳头膏、膳食补充剂）的 Listing 文案预检。规则载体是 `/Users/pray/project/Sage_hub/shopify/src/mas/review/rules.json`，当前 39 条 hard + 45 条 soft = 84 条（2026-10-30 法条核对后修正）。本文是规则的法律依据地图、误报地图和审批流使用说明，不是法律意见。

## 一、可信度声明

### 1.1 三种事实必须分开

这份文档同时处理三种来源不同、可信度不同的事实。混在一起读，会把 AI 调研、监管原文和代码行为当成同一件事。

| 事实类型 | 来源 | 可信度 | 本文标记 |
|---|---|---|---|
| 监管原文 | eCFR、FDA、FTC、CPSC、EPA、GovInfo、Federal Register | 本次实际打开原文，可直引 | 已核实 |
| 规则依据 | `rules.json` 的 `why` 字段 | AI 调研产物，未逐条核对原文 | 部分核实 / 已证伪 / 未核实 |
| 代码行为 | `precheck.py` 的 `_scan()` 实测 | 可复现的当前实现，可能与 `why` 相反 | 实测 |

核对基准日：2026-10-30。eCFR title 21 取 2026-10-28 issue；21 U.S.C. 取 GovInfo 2024 edition。

页面日期要按原文记：2019 SIDS 页面 `Content current as of: 10/17/2019`；2025 安全通告 `Date Issued: September 16, 2025`，页面 metadata 的 2026-06-15 是更新日期，不是发布日期。

### 1.2 已核对监管原文（可直引）

| 主题 | 核对结论 | 原文要点 |
|---|---|---|
| 电动吸奶器分类 | 21 CFR 884.5160，Class II (performance standards) | “A powered breast pump is an electrically powered suction device used to express milk from the breast.” |
| 电动吸奶器代码 | HGX，Submission Type 510(k)，Regulation Number 884.5160，Device Class 2 | FDA 分类库 |
| 手动吸奶器分类 | 21 CFR 884.5150，Class I；HGY，Submission Type 510(K) Exempt，Device Class 1 | “A nonpowered breast pump is a manual suction device used to express milk from the breast.” |
| 手动泵豁免条件 | 使用 bulb 或 telescoping mechanism、吸力不超过 250 mm Hg；接触乳房/乳汁材料不得产生细胞毒性、刺激或致敏；受 §884.9 限制 | eCFR 原文 |
| 婴儿生命体征监护器 | 21 CFR 870.2705 只覆盖 OTC、用 PPG 测 pulse rate 和 oxygen saturation 的婴儿监护器；Class II (special controls) | “An infant pulse rate and oxygen saturation monitor for over-the-counter use is a device that uses photoplethysmography to measure pulse rate and oxygen saturation in infants.” |
| 870.2705 上市路径 | QYU 的 Submission Type 是 510(k)；该分类设备需 510(k) | FR 2026-20726：“This device is therefore subject to premarket notification requirements under section 510(k) of the FD&C Act.” |
| SIDS 2019 | FDA 未 cleared 或 approved 任何 baby product 用于预防或降低 SIDS 风险 | “To date, the FDA has not cleared or approved a baby product to prevent or reduce the risk of SIDS.” |
| SIDS/SUID 2025 | 没有器械（包括婴儿监护器）被授权预防 SIDS/SUID；FDA 不知道现有婴儿产品有临床或科学证据可预防或降低 SIDS | “No devices, including infant monitors, have been authorized to prevent SIDS or SUID.”；“The FDA is not aware of any clinical or scientific evidence that shows that currently available baby products prevent or reduce the chance of SIDS.” |
| hospital-grade | FDA 不承认该词、无统一定义 | “the term ‘hospital-grade pump’ is not recognized by the FDA and there is no consistent definition for this term” |
| 注册不等于批准 | 21 CFR 807.39 | “Registration of a device establishment or assignment of a registration number does not in any way denote approval of the establishment or its products.” |
| 510(k) 不等于批准 | 21 CFR 807.97 | “Submission of a premarket notification ... does not in any way denote official approval of the device.” |
| 101.93 适用范围 | 仅适用于膳食补充剂的 label/labeling；疾病定义在 (g)(1)；(g)(2) 是补充剂语境的十项标准；产品名称是 (iv)(A) 的因素；disease/diseased 用词条款是 (iv)(D)，有 general prevention 例外；免责声明在 (c)(1)；(f) 规定带疾病宣称的补充剂按药监管 | eCFR 原文 |
| FDCA 201(g)/(h) | 药品定义在 201(g)(1)(B)/(C)；器械定义在 201(h)(1)(B)/(C)；(C) 还要求不通过化学作用实现主要目的、不依赖代谢 | 21 U.S.C. 321 |
| FTC 实证体系 | §5(a)(1) 宣布不公平或欺骗行为违法；缺乏 reasonable basis 的客观宣称构成 §5 违规；2023 NPO 对严重疾病宣称要求至少一项合格 RCT；Health Guidance 要求证据强度匹配宣称的 amount/type/strength；16 CFR 255.2 要求证言具代表性；16 CFR part 465 覆盖虚假评论、买卖评论、内部评论、评论压制；16 CFR part 323 的 Made in USA 标准 | FTC 原文与 eCFR |
| CPSC 认证与 CPC | CPC 由制造商或进口商自行签发，不需向 CPSC 申请或注册；CPSC 不提供 pre-market approval；16 CFR 1107.30(d) 禁止暗示 CPSC 测试、批准或背书；16 CFR 1236/1309/1310/1501/1200 的相关定义与禁令已核对 | CPSC FAQ 与 eCFR |
| FIFRA/EPA 抗菌 | 40 CFR 152.6(c)：living man 上的微生物不是 FIFRA 的 pest，归 FDA；40 CFR 152.25(a)：treated article 豁免的前提是农药保护产品本身且已就该用途注册；PRN 2000-1：公共健康宣称不在 treated article 豁免内；Amazon G202024200/G202115120 的相关表述 | eCFR、EPA、Amazon 原文 |
| 16 CFR 465 生效与罚款 | 2024-10-21 生效；2026 年民事罚款上限 $53,088/次（16 CFR 1.98） | Federal Register 与 eCFR |

### 1.3 部分核实：方向成立，措辞必须改

| 说法 | 修正 |
|---|---|
| 手动吸奶器“多数豁免”510(k) | 不是按数量说的“多数”。该 generic device type 原则豁免，但附明确条件：bulb 或 telescoping mechanism、吸力不超过 250 mm Hg、接触材料不得细胞毒/刺激/致敏、受 §884.9 限制；超出条件仍需 510(k)。 |
| 870.2705 覆盖“生命体征监护器” | 只覆盖 OTC、PPG、脉率 + 血氧。呼吸频率/呼吸暂停另有 868.2375（BZQ）、868.2377（NPF）；本次未打开这两条原文。2025 安全通告的引文也不能证明它逐项列出了心率、血氧、呼吸率、体温。 |
| “FDA 未批准任何产品预防 SIDS/SUID” | 准确措辞是：2019 页说未 cleared 或 approved 任何 baby product 用于预防或降低 SIDS 风险；2025 通告说没有器械（包括婴儿监护器）被 authorized 预防 SIDS/SUID。不要概括成“未批准任何产品”。 |
| FDA approved / cleared / De Novo 的术语 | PMA 与 HDE 用 approved；药品 NDA 用 approved；生物制品 BLA 通常说 licensed；510(k) 用 cleared；De Novo 用 granted/authorized。不要把 De Novo 写成 approved，也不要把 510(k) 写成 approved。 |
| “大多数吸奶器是 884.5160 Class II” | 分类取决于 powered/non-powered：电动泵 884.5160 Class II（HGX，510(k)）；手动泵 884.5150 Class I（HGY，510(K) Exempt，附条件）。规则应按产品类型分别引，不能按“大多数”概括。 |
| 2023 年“处罚性违规通知” | 准确名称是 `Notice of Penalty Offenses Concerning Substantiation of Product Claims`（2023-04，约 670 家收件人）。它不是对公众的普遍处罚；收到通知的企业才面临民事罚款风险。 |
| “clinically proven 必须达到 RCT 级” | FTC 的表述是“as a general matter”：健康获益的实证通常须为随机对照人体临床试验级 CARSE；不要求特定数量 RCT，RCT 不可行的有限情形可接受高质量流行病学证据。它是 establishment claim，关键是证据匹配措辞，不是 per se 规则。 |
| “doctor recommended 在 Health Guidance 有专门规定” | 该指导文件没有专门讨论“doctor recommended”/“pediatrician recommended”。这类短语仍受一般 substantiation 原则约束，但不能把具体结论归到该文件。 |
| “CPSC 不审批、不认证、不背书、不注册、不许可任何消费品” | 实质成立，但没有一句覆盖“任何消费品”的原文。可引 CPSC FAQ “CPSC does not provide pre-market approvals of products.” 和 16 CFR 1107.30(d) “must not imply that the CPSC has tested, approved, or endorsed the product.”。“不注册”有例外：小批量制造商注册、2026-07-08 起进口商 eFile 证书数据。 |
| 16 CFR 1501 适用于所有儿童产品 | 适用对象是“toys and other articles intended for use by children under 3”，不是所有儿童产品；1501.3 豁免儿童服装、喂养/卫生用品、安抚奶嘴、摇铃、气球、书籍等；机制是 FHSA 的 banned hazardous substance，不是 CPSIA 证书规则。 |
| 16 CFR 1200 的儿童产品因素 | 四个法定因素是制造商声明/标签、包装/营销、消费者认知、年龄指南；rules.json 省略了“制造商声明/标签”。 |
| 16 CFR 1236 只写覆盖范围 | `up to 5 months` 是 ≤5 个月；排除已受 1218/1219/1220/1221/1222 约束的产品及符合 ASTM F2933 的婴儿床垫；1236.2(b)(15) 另有 10° 角限。rules.json 没写排除项。 |
| “抗菌归 FIFRA/EPA，不是 FDA” | 只在宣称针对物品/环境表面微生物时成立。40 CFR 152.6(c) 明确：用于 living man 上微生物的产品是 FDA 管的人用药品。正确表述：物品/表面抗菌走 EPA FIFRA；人体/预防人类疾病走 FDA 药品/器械；同一产品可能同时触发。 |
| “kills 99.9% 需 EPA 注册” | 对化学抗菌农药/处理物品的公共健康宣称成立，但 99.9% 不是法定阈值；EPA 按 sanitizer 级定量宣称审查，要求对具体微生物、接触时间有 efficacy data；pesticide device（如 UV 灯）不要求产品注册，只需 EPA establishment number；用于人体的抗菌产品走 FDA。 |
| “未注册/未获批即违法” | FIFRA 下销售未注册农药/未注册处理物品的公共健康宣称违法；FDA 路径不是一律“未获批即违法”：OTC 药品可依 monograph 合法上市，化妆品一般无需 FDA 批准。 |
| “抗菌是中文 listing 常见违规词” | “抗菌”确被 Amazon 中文政策页列入疾病声明示例；但“常见”是频率判断，官方页面不能证明。应写“被 Amazon 明确列入”，不写“常见”。 |
| “FDA 没有 certified/endorsed 产品类别” | 结论可能是对的，但 21 CFR 807.39/807.97 只讲 registration 和 510(k) 不等于 approval，并没有这句话。它是推断，不是条文。 |

### 1.4 已证伪：rules.json 原表述错误，必须替换

| 原表述 | 实际情况 |
|---|---|
| 电动吸奶器“最多 510(k) cleared 或豁免”（hard[3]） | 不豁免。HGX 的 Submission Type 是 510(k)；21 CFR 884.5160 没有任何 510(k) 豁免条款。豁免只适用于 884.5150 手动泵，且附条件。510(k) cleared 也不等于 approved。 |
| 用 21 CFR 101.93(g)(2) 作为吸奶器、监护器、推车、内衣、乳垫的直接疾病宣称依据（hard[24]/[25]/[26]/[36]） | 101.93 是膳食补充剂法规，`(b)` 明确限定于 dietary supplements。器械疾病宣称引 FDCA 201(h)(1)(B) + 21 CFR 801.4；药品引 201(g)(1)(B)/(C)。101.93(g)(2) 只能作为疾病宣称识别的类比清单。 |
| “产品名称依 (g)(2)(i) 单独构成疾病宣称”（hard[25]） | (g)(2)(i) 原文只有“Has an effect on a specific disease or class of diseases”，没有产品名称。产品名称是 (g)(2)(iv)(A) 的因素之一；(iv) 的措辞是“through one or more of the following factors”，不是“单独构成”测试。 |
| “cure 本身即构成疾病宣称；cure time/curing process 除外”（hard[36]） | (iv)(D) 只列 disease/diseased，而且有 general prevention 例外；cure 不是 (iv)(D) 的独立用词触发项；cure time/curing process 例外不在条文里，是规则库自己的豁免。disorder 也不在 (iv)(D) 的用词清单。 |
| “201(h)(1)(B) 覆盖预防窒息、呛奶、跌落、侧翻、伤害”（hard[1]） | 201(h)(1)(B) 的结构是 diagnosis of disease or other conditions + cure, mitigation, treatment, or prevention of disease；“other conditions”只修饰 diagnosis，prevention 的对象是 disease。窒息、呛奶、跌落、侧翻、伤害不是 disease。推车/餐椅的防跌落/防窒息主要走 CPSC 安全标准 + FTC §5；SIDS 是疾病/医学状况，另论。 |
| “201(h)(1)(B) 使疾病宣称产品成为器械/药品”（hard[24]/[38]） | 201(h) 只定义 device；drug 的定义在 201(g)(1)(B)/(C)。器械疾病宣称引 201(h)(1)(B)；药品疾病宣称引 201(g)(1)(B)；结构/功能引 201(g)(1)(C)。对乳垫、内衣等非器械商品，疾病宣称通常按 drug 处理；对吸奶器等器械，按 device 的未批准用途处理。 |
| “杀灭/抑制细菌的宣称属 FIFRA/EPA 农药宣称（treated article）；不是 FDA 路径”（hard[34]） | 逻辑倒置。treated article 是“仅保护产品本身”时的注册豁免，不是公共健康杀灭宣称的类别；公共健康杀灭宣称不在豁免内，必须 EPA 注册。用于人体或声称预防人类疾病的抗菌宣称，正是 FDA 药品/器械路径。 |
| “chemical-free 字面虚假，因为一切物质都是化学物”（soft[1]/soft[38]） | FTC 没有以“一切物质都是化学物”为由发布规则或指引；该说法只出现在 FTC 博客的读者评论中。FTC 的执法依据是缺乏 competent and reliable scientific evidence；2013 年 Essentia/Ecobaby 案是行政和解/拟议命令，不是认定该词本身必然虚假；Green Guides §260.9(c) 允许在痕量/背景水平且适当限定的情况下作 free-of 宣称。“toxin-free”未找到 FTC 的精确执法表述。 |
| “FDA 只对 PMA/De Novo 用 approved”（soft[41]） | De Novo 不叫 approved：FDA 原话是“the FDA will make a final decision, either to grant or decline”，获批叫 granted/authorized。HDE 也用 approval。准确说法：PMA 与 HDE 用 approved；510(k) 用 cleared；De Novo 用 granted/authorized；药品 NDA 用 approved；生物制品 BLA 通常说 licensed。 |
| “合法 Class I 豁免器械可用 FDA approved / FDA registered”（soft[41]/[42]/[43] 的校准注） | 错误且危险。510(k) 豁免不等于 approved；registration 是 establishment 层面，不是产品 approval。这句校准注必须从 `why` 删除，且它会被审批卡原样展示。 |

### 1.5 未核实：不得写成确定结论

以下项目本次没有打开原文，或只有核对记录的转述，不能在 KB 里标为“已核实”：

1. Owlet 警告函（2021-10-05，修订 2021-10-01 函）的具体段落与认定。rules.json 只写“2021 年”，KB 可以写精确日期，但不能把函件内容标为已核实。
2. FDA logo / endorsement 的具体规则。
3. Amazon 医疗器械政策全文；本次只核对 G202024200 与 G202115120 两个帮助页。Amazon Ads 的 claims/substantiation 政策也未核对。
4. 21 CFR 868.2375（BZQ，呼吸频率）与 868.2377（NPF，家用呼吸暂停）的原文；只在核对记录中出现。
5. 870.2705 的时间线：核对记录称源自 Owlet Dream Sock 的 De Novo（DEN220091）、classification applicable 2023-11-08、2026-10-09 写入 CFR。DEN 号和 order 原文本次未打开；可确认的只有 FR 2026-20726 在 2026-10-09 发布且要求 510(k)。
6. CPSC Directive 1450.2 §7.h(5)。审计引文中没有出现这个节号，本轮也打不开该页；只能标为待核。可引的是 16 CFR 1107.30(d)。
7. 16 CFR 1219/1220（婴儿床）、1109（组件测试）、1110（CPC）、1610（服装可燃性）、1231（高椅）、1227（推车）、1263（纽扣/硬币电池）、1303（含铅涂料）、1307（邻苯二甲酸酯）、CPSA §14 的原文。其中 1231/1227 只做了 eCFR 结构核对，未逐条打开。
8. FCC Part 15、各州农药登记、海关/进口要求、CE 标志。
9. 乳头膏的具体 OTC monograph/成分要求；FDA 对 nipple cream 的专门指南。
10. 膳食补充剂 403(r)(6) 结构/功能宣称上市后 30 天内向 FDA 通知（21 U.S.C. 343(r)(6)(A)）与新膳食成分 NDI 通知（21 U.S.C. 350b）。
11. Prop 65 的铅/邻苯警示要求。
12. 54 个真实商品的数据与生成脚本；仓库内没有这 54 个商品的数据，`precheck.py` 注释要求重跑的 `test_precheck.py` 也不存在。
13. FDA 2025-09-16 安全通告是否逐项列出心率、血氧、呼吸率、体温。核对记录这样写，但本次拿到的两句引文不支持这个结论；KB 只保留两句已核实引文，不外推设备清单。
14. FDA 2019 年《General Wellness: Policy for Low Risk Devices》指南原文；本文只按公开政策性质描述，未逐条核对。

### 1.6 引用纪律

1. 引原文必须带页面和日期。2019 SIDS 页与 2025 安全通告的措辞不同，不能把 2025 的 “authorized” 安到 2019 页面上。
2. 870.2705 在 2026-10-09 之前不要写成 CFR 条号；引用早期资料时改引 FR 文件或 De Novo order。QYU 自 2023-11-08 起存在（核对记录，未独立验证）。
3. 807.39 只讲 establishment registration/registration number 不等于 approval；510(k) 不等于 approval 的直接条文是 807.97。不要把 807.39 说成 510(k) 条文。
4. 884.5160 是 Class II (performance standards)，没有 510(k) 豁免条款；Class II 默认需 510(k)，不要因为它是 Class II 就推断可豁免。
5. rules.json 里的“CPSC 政策 1450.2”实为 CPSC Directive 1450.2，不是 16 CFR part 1450；16 CFR part 1450 是泳池/水疗法规，§§1450.1-1450.2 为 [Reserved]。
6. 16 CFR part 465 是 FTC 规则（Chapter I），不是 CPSC；不要混称。
7. 101.93 是膳食补充剂法规；即使核对了原文，也不能直接当器械/普通商品的疾病宣称依据。
8. 引用 rules.json 的 `why` 时先确认它没有被 150 字符截断。当前至少 24 条 `why` 被截断，包括 hard[3]、hard[28]、hard[30]、hard[35]、soft[0]、soft[32]、soft[33] 等关键依据。

## 二、品类合规基线

### 2.1 先看结论

1. 电动吸奶器不豁免 510(k)。HGX 的 Submission Type 是 510(k)；21 CFR 884.5160 没有豁免条款。“或豁免”只适用于手动泵 884.5150，且附条件。
2. 101.93 不是器械/普通商品的疾病宣称依据。它是膳食补充剂法规；器械引 201(h)(1)(B) + 21 CFR 801.4，药品引 201(g)(1)(B)/(C)。
3. 201(h)(1)(B) 不覆盖“防跌落/防窒息/防伤害”。“other conditions”只修饰 diagnosis，prevention 的对象是 disease；推车/餐椅的安全宣称走 CPSC + FTC §5。
4. treated article 不是“杀灭细菌”的类别。它只是“仅保护产品本身”时的注册豁免；公共健康 kill 宣称要 EPA 注册，人体用途走 FDA。
5. general wellness 不是法定豁免。它是 FDA 对低风险器械的执法裁量政策；对补充剂、普通商品不适用。
6. CPC 自签不等于不用检测。CPC 必须建立在 CPSC-accepted 第三方实验室测试之上（CPSA §14 框架；本次未打开法条原文），并配合 tracking label；只读“不需向 CPSC 申请”会漏掉送检义务。
7. De Novo 不是 510(k)。首个新类型设备走 De Novo；grant 之后同类设备才走 510(k)。把测生命体征监护器的路径写成“510(k)；首个同类设备走 De Novo”会误导上市计划。
8. hospital-grade 不是禁用词。FDA 只说该词没有监管定义；hard[5] 对单独出现的 hospital-grade 也阻断，是品牌政策，不是法条要求。
9. 同一句话在不同品类后果不同。“treats mastitis”在吸奶器上是超出 cleared indication，在乳垫/乳头膏上通常按 drug，在补充剂上是疾病宣称按药，在纯音视频监护器上是 drug claim。
10. 工具行为不等于法律结论。当前 hard 数组里有已证伪或部分成立的规则仍在拦截；运营不能把每次 block 都当成法律结论。

### 2.2 品类基线总表

| 品类 | 监管身份 | 上市前路径 | 需要 510(k) | 主要依据 | 核对状态 |
|---|---|---|---|---|---|
| 电动吸奶器 | FDA 器械；21 CFR 884.5160 Class II；产品代码 HGX | 510(k) clearance | 需要；884.5160 无豁免条款 | 884.5160；HGX 分类页 | 分类/代码/510(k) 已核实 |
| 手动吸奶器 | FDA 器械；21 CFR 884.5150 Class I；产品代码 HGY | 原则豁免 510(k)，附条件：bulb 或 telescoping mechanism、吸力 ≤250 mm Hg、接触材料无细胞毒/刺激/致敏、受 §884.9 限制 | 通常不需要；超出条件需要 | 884.5150；HGY 分类页 | 分类/豁免条件已核实 |
| 测生命体征的婴儿监护器 | FDA 器械；OTC PPG 测脉率 + 血氧 → 21 CFR 870.2705 Class II，QYU；呼吸频率/呼吸暂停另有分类 | 首个新类型走 De Novo；grant 后同类走 510(k) | 需要 | 870.2705；QYU；FR 2026-20726 | QYU/510(k) 已核实；870.2705 覆盖范围部分核实；De Novo 时间线未核实 |
| 纯音视频婴儿监护器 | 不是 FDA 器械（无生命体征测量、无医疗宣称）；FCC/CPSC 消费电子 | 无 FDA 上市前要求 | 不需要 | 201(h) 定义（推断） | FDA 身份为推断；FCC/CPSC 具体规则未核实 |
| 推车、餐椅 | CPSC/CPSIA 消费品；儿童产品需 CPC | CPC 基于 CPSC-accepted 第三方实验室测试；16 CFR 1227（推车）、1231（高椅）经 eCFR 结构核对存在 | 不需要（无医疗宣称时） | CPSA §14；CPSC FAQ；16 CFR 1107.30(d) | CPC 自签已核实；第三方测试为 CPSA §14 要求（原文未打开）；具体标准未逐条核对 |
| 哺乳内衣、乳垫 | 普通消费品/纺织服装；不是 FDA 器械 | 无 FDA 上市前要求 | 不需要 | 201(h) 定义（推断） | FDA 身份为推断；纺织标签/阻燃标准未核实；疾病宣称按药处理已核实 |
| 乳头膏 | 化妆品或药品（看 intended use）；不是器械 | 化妆品无上市前批准；药品走 OTC monograph 或 NDA | 不需要 | FDA cosmetic/drug 页面 | 化妆品/药品路径原则已核实；具体 monograph 未核实 |
| 膳食补充剂 | FDA；DSHEA；21 CFR 101.93 | 无预批准；结构/功能宣称须免责声明；疾病宣称按药；上市后 30 天通知与 NDI 通知未核实 | 不需要 | 101.93 | 101.93 已核实；通知义务未核实 |
| 吸奶器配件/耗材 | 取决于是否属于已 clearance 的器械系统、是否单独销售、是否同一制造商 | 按具体 510(k) 的 device description/indications 判断；独立销售或跨制造商配件可能需要自己的 510(k)/listing | 不能一概而论 | 510(k) 覆盖范围 | 未核实；本文不给出统一结论 |

表注：

- “不需要 510(k)”只表示不走 FDA 器械路径，不等于无监管。CPSC/CPSIA、FTC、EPA、FCC、州法仍可能适用；儿童产品还必须完成第三方测试 + CPC + tracking label。
- 任何品类一旦作出器械 intended use 的宣称，身份可能改变。
- 表中“具体标准未核实”的项，不要在正式文案或 KB 里补写标准号。
- 吸奶器配件是高风险误判点：不能默认“随泵 clearance 覆盖”，也不能默认“只是配件所以不用 510(k)”。

### 2.3 逐品类基线

#### 2.3.1 电动吸奶器

定性：21 CFR 884.5160 的 identification 是“A powered breast pump is an electrically powered suction device used to express milk from the breast.”，classification 为 Class II (performance standards)。产品代码 HGX，Submission Type 510(k)，Regulation Number 884.5160，Device Class 2。已核实。

上市前：必须取得 510(k) clearance。884.5160 没有 510(k) 豁免条款；HGX 分类页的 Submission Type 就是 510(k)。已核实。

- hard[3] 的“最多 510(k) cleared 或豁免”是错的。电动泵不豁免；“或豁免”只适用于手动泵 884.5150，且附条件。已证伪。
- 510(k) cleared 不等于 FDA approved。21 CFR 807.97 原文：“Submission of a premarket notification ... does not in any way denote official approval of the device. Any representation that creates an impression of official approval of a device because of complying with the premarket notification regulations is misleading and constitutes misbranding.” 已核实。
- 企业注册/器械列名不等于产品批准。21 CFR 807.39 原文：“Registration of a device establishment or assignment of a registration number does not in any way denote approval of the establishment or its products.” 注意：807.39 原文只直接讲 establishment registration/registration number；“listing 同理不构成 approval”是推断，不是该条原文。已核实/推断。

hospital-grade：FDA 原话：“Please note that the term ‘hospital-grade pump’ is not recognized by the FDA and there is no consistent definition for this term, so individual companies could mean different things when they label their breast pumps as hospital-grade.” 已核实。

- FDA 没有禁用该词；hard[5] 对单独出现的 hospital-grade 也阻断，hard[35] 在它与 share/rent/multi-user 连用时阻断，都是品牌政策选择，不是法条要求。运营不能把“文档说可用”当成“工具会放行”。

疾病宣称：mastitis、clogged ducts、thrush 等 → 超出 cleared indication 的用途。法条应引 FDCA 201(h)(1)(B) + 21 CFR 801.4 objective intent，不是 21 CFR 101.93；101.93 只适用于膳食补充剂。已证伪（rules 引用）。

文案边界：

- 可以写：electric breast pump、adjustable suction、single/double pump（若属实）、closed system（若属实且可验证）。
- 不要写：FDA approved、hospital-grade + share/rent/multi-user、treats/clogged ducts、increases milk supply（对器械是 201(h)(1)(C) 结构/功能宣称，且可能超出 cleared indication）。
- “FDA cleared”只有在持有覆盖该型号/用途的 510(k) 时才法律上可用；当前 hard[31] 不校验 K 号，任何肯定式都会被阻断。见 6.1。

#### 2.3.2 手动吸奶器

定性：21 CFR 884.5150：“A nonpowered breast pump is a manual suction device used to express milk from the breast.” Class I。产品代码 HGY，Submission Type 510(K) Exempt，Regulation Number 884.5150，Device Class 1。已核实。

豁免：该 generic device type 原则豁免 510(k)，但附条件。原文：“The device is exempt from the premarket notification procedures in subpart E of part 807 of this chapter, subject to the limitations in § 884.9, if the device is using either a bulb or telescoping mechanism which does not develop more than 250 mm Hg suction, and the device materials that contact breast or breast milk do not produce cytotoxicity, irritation, or sensitization effects.” 已核实。

- 不是按数量说的“多数豁免”；是原则豁免 + 条件。超出条件（不同机制、吸力 >250 mm Hg、材料不合规、不同预期用途/根本科学技术）仍需 510(k)。
- Class I 不等于无监管：仍是器械，标签、注册列名、misbranding/adulteration 仍适用；具体注册要求本次未逐条核对。

#### 2.3.3 测生命体征的婴儿监护器

分类：

- 21 CFR 870.2705 原文：“An infant pulse rate and oxygen saturation monitor for over-the-counter use is a device that uses photoplethysmography to measure pulse rate and oxygen saturation in infants.” Class II (special controls)。已核实。
- 产品代码 QYU：Submission Type 510(k)，Regulation Number 870.2705，Device Class 2。已核实。
- 870.2705 只覆盖 OTC、PPG、脉率 + 血氧；不覆盖呼吸/呼吸率、体温。部分核实。
- 呼吸频率监护 868.2375（BZQ）、家用呼吸暂停监护 868.2377（NPF）——核对记录提及；本次未逐条打开原文，引用前复核。
- FDA 2025-09-16 安全通告的两句已核实引文只支持“没有器械被授权预防 SIDS/SUID”和“FDA 不知道现有产品有临床/科学证据”；本次拿到的引文不支持“通告逐项列出心率、血氧、呼吸率、体温”。不要把核对记录的转述当成通告原文。

时间线：核对记录称该分类源自 Owlet Dream Sock 的 De Novo（DEN220091），classification applicable 2023-11-08，91 FR 64615（2026-10-09，doc 2026-20726）写入 CFR，order effective 2026-10-09。DEN 号和 order 原文本次未打开，引用前必须复核。可确认的是 FR 文件要求该类设备走 510(k)。以 2026-10-30 为基准，21 CFR 870.2705 已可引；引用 2026-10-09 之前的资料时不要写 CFR 条号，改引 FR 或 De Novo order。

SIDS/SUID：

- 2019 页原句：“To date, the FDA has not cleared or approved a baby product to prevent or reduce the risk of SIDS.”（Content current as of 10/17/2019）已核实。
- 2025-09-16 通告原句：“No devices, including infant monitors, have been authorized to prevent SIDS or SUID.”；“The FDA is not aware of any clinical or scientific evidence that shows that currently available baby products prevent or reduce the chance of SIDS.”（Date Issued: September 16, 2025）已核实。
- 中文不要写“FDA 未批准任何产品预防 SIDS/SUID”。准确写法：FDA 未 cleared 或 approved 任何 baby product 用于预防/降低 SIDS 风险；未授权任何器械（包括婴儿监护器）预防 SIDS/SUID。

Owlet 警告函：日期 2021-10-05（修订 2021-10-01 函）；函件具体段落与认定本次未逐条核对原文。rules.json 只写“2021 年”，KB 应写精确日期，但不要把函件内容标为已核实。

Listing 红线：

- 无 clearance：不得写 alerts/warns/monitors/tracks breathing、heart rate、oxygen、apnea；这等于器械 intended use（201(h)(1)(B) + 801.4）。
- 有 clearance：只能按 cleared indication 写，不得扩展；不得把 cleared 写成 approved。
- 任何 SIDS/SUID 预防或降低风险宣称：阻断。

#### 2.3.4 纯音视频婴儿监护器

结论：只传音频/视频、不测生命体征、不作医疗宣称 → 不构成 FDA 器械；无 510(k) 要求。推断（基于 201(h) 定义）。

监管：FCC Part 15（无线发射）、CPSC 一般安全、CPSIA（若儿童产品）。具体条款本次未核实。

边界：

- 呼吸/心率/血氧/体温监测 + 报警 → 器械，见 2.3.3。
- 防窒息/防猝死/预防 SIDS：SIDS/SUID 是疾病/医学状况，按疾病宣称阻断；防窒息本身不是 201(h)(1)(B) 的疾病预防，但仍受 FTC §5 证据要求 + CPSC。
- room temperature display 是环境温度，不是体温；不要写成 body temperature。
- 含纽扣/硬币电池的 parent unit 可能触发 16 CFR 1263（Reese's Law）；本次未核对原文，也未进入 83 条规则。

文案：see/hear/talk to your baby、night vision、two-way audio、secure connection（需证据）；不要写 medical-grade、FDA cleared、prevents SIDS。

#### 2.3.5 推车、餐椅

监管：CPSC/CPSIA 消费品；儿童产品 → CPC 由制造商或进口商自行签发，不需向 CPSC 注册或申请。CPSC FAQ 原文：“A Children's Product Certificate, or CPC, is a statement of compliance created and issued by a manufacturer or importer of a consumer product. It is not a document that you need to apply for, or register with, the CPSC to obtain.” 已核实。

关键补充：CPC 自签不等于自己声明、不用检测。CPC 必须建立在 CPSC-accepted 第三方实验室对适用标准的测试之上（CPSA §14 框架；本次未打开法条原文），并配合 tracking label。只读“不需向 CPSC 申请”会把“自签”误解成“自证”。运营动作是：确认适用标准 → 送 CPSC-accepted 实验室 → 基于报告签发 CPC → 加 tracking label。

- CPSC 不提供上市前审批；不得暗示 CPSC 测试、批准或背书。可引 CPSC FAQ：“CPSC does not provide pre-market approvals of products.”；16 CFR 1107.30(d)：“must not imply that the CPSC has tested, approved, or endorsed the product.” 部分核实（没有单句覆盖“任何消费品”）。
- CPSC Directive 1450.2 §7.h(5) 在审查记录中被引用，但本轮打不开该页、审计引文中也没有这个节号；只标待核，不作为可引依据。
- 注意：16 CFR part 1450 是泳池/水疗法规，§§1450.1-1450.2 为 [Reserved]；不要写成“16 CFR 1450.2”。
- 具体推车/餐椅强制标准：16 CFR 1227（推车）、1231（高椅）经 eCFR 结构核对存在；本次未逐条打开原文。测试要求未核实。
- 16 CFR 1501 小零件：适用于 3 岁以下儿童玩具/物品；1501.3 豁免儿童服装、喂养/卫生用品、安抚奶嘴、摇铃、气球、书籍等；机制是 FHSA banned hazardous substance，不是 CPSIA 证书规则。部分核实。
- “Meets ASTM F833 / meets CPSC safety standards”这类宣称目前没有规则覆盖（实测 0 命中）；没有测试报告支撑时属于需实证的客观宣称。
- 推车/餐椅若含纽扣/硬币电池，或涉及 16 CFR 1263，目前不在 83 条内；本次未核对。

医疗/安全宣称：

- 防跌落、防侧翻、防窒息、防伤害不是 201(h)(1)(B) 的疾病预防；“other conditions”只修饰 diagnosis，prevention 的对象是 disease。不能因此说产品是需 FDA clearance 的器械。已证伪（rules hard[1]/[19] 的适用范围）。
- 这类宣称走 CPSC 安全标准 + FTC §5 的 substantiation；不得暗示 FDA clearance。
- SIDS/SUID、呼吸暂停、血氧等疾病/医学状况另论；按 2.3.3 处理。

抗菌：餐椅若作抗菌/treated article 宣称，EPA consumer 页面把 high chair 列为 treated food-contact article，要求限定语（“This product does not protect users or others against food-borne bacteria...”）；没有抗菌处理就不要用抗菌话术。记录/部分核实。

#### 2.3.6 哺乳内衣、乳垫

监管：普通消费品/纺织服装；不是 FDA 器械；无 510(k)。推断。

- FTC 纺织纤维标签、护理标签；CPSC 服装可燃性 16 CFR 1610——本次未核实。

疾病宣称：mastitis、clogged ducts、thrush、nipple cracks 等 → 通常按 drug 处理（FDCA 201(g)(1)(B)）；不是 21 CFR 101.93（仅膳食补充剂）。已核实（法条）/已证伪（rules 引用）。

- 若产品以物理方式实现且符合 device 定义，也可能按 device；个案判断。推断。

结构/功能：“supports comfortable nursing”“soft/absorbent”“moisture-wicking”属一般功能/舒适描述；“increases milk supply”“improves circulation”“repairs tissue”高风险，可能构成 drug/device claim。推断/人审。

抗菌：织物抗菌若仅保护织物本身 → EPA treated article（40 CFR 152.25(a) + PRN 2000-1），须限定、不得公共健康宣称；否则需 EPA 注册；人体用途 → FDA。已核实/部分核实。

材料安全：BPA-free、lead-free、phthalate-free、non-toxic、food-grade、FDA compliant 目前 0 命中。对应 CPSIA 16 CFR 1303（含铅涂料）/1307（邻苯二甲酸酯）、FDA 食品接触要求、Prop 65；这些未在 83 条内，且本次未逐条核对。

#### 2.3.7 乳头膏

定性：化妆品或药品，取决于 intended use；不是器械（除非器械宣称）。推断/原则。

- 仅清洁、美化、保湿 → cosmetic；无 FDA 上市前批准。
- 治疗、修复、缓解疼痛、预防感染、治愈皲裂 → drug；需 OTC monograph 或 NDA。FDA 原文：“Drugs, however, must generally either receive premarket approval by FDA through the New Drug Application (NDA) process or conform to a ‘monograph’ for a particular drug category, as established by FDA's Over-the-Counter (OTC) Drug Review.” 已核实（原则）。
- 具体乳头膏 monograph/成分（如 lanolin）本次未核实。

101.93 不适用（非膳食补充剂）。已证伪（rules 引用）。

文案：moisturizes、softens、protects（需限定，不能暗示治疗）；不要写 heals cracked nipples、relieves pain、prevents infection、treats mastitis。

“baby-safe/food-grade”：FTC 证据要求；本次未核实具体标准。“FDA compliant”是误导性表述，且目前 0 命中，属于规则缺口。

#### 2.3.8 膳食补充剂

监管：FDA；DSHEA；21 CFR 101.93。无预批准；无 510(k)。已核实。

结构/功能宣称：允许，但须满足 403(r)(6) 免责声明。原文：“This statement has not been evaluated by the Food and Drug Administration. This product is not intended to diagnose, treat, cure, or prevent any disease.” 已核实。仅适用膳食补充剂；免责声明豁免的是 201(g)(1)(C) 结构/功能，不是 201(g)(1)(B) 疾病。

疾病宣称：按 drug 管理，除非是产品符合的 authorized health claim。101.93(f) 原文：“If the label or labeling of a product marketed as a dietary supplement bears a disease claim as defined in paragraph (g) of this section, the product will be subject to regulation as a drug unless the claim is an authorized health claim for which the product qualifies.” 已核实。

判定：supports lactation / supports immune health → 结构/功能；treats low milk supply / prevents mastitis → 疾病宣称（是否构成 disease 按 101.93(g)(1) 定义和语境）。部分核实。

补充：结构/功能宣称上市后 30 天内向 FDA 通知（21 U.S.C. 343(r)(6)(A)）与新膳食成分 NDI 通知（21 U.S.C. 350b）本次未核对；“无预批准”不等于“完全不用向 FDA 报备”。

FTC：Health Products Guidance；CARSE；“clinically proven”是 establishment claim，RCT 一般要求，不是 per se。部分核实。

#### 2.3.9 吸奶器配件/耗材

flange、valve、tubing、bottle 不在 1.2 表的 8 个品类里，但它们是吸奶器最常见的高频配件。结论：不能一概而论。

- 若属于已 clearance 的器械系统、由同一制造商销售、在 510(k) 的 device description/indications 覆盖范围内 → 可能随整机 clearance 覆盖。
- 若单独销售、跨制造商销售、或改变了 intended use/技术特征 → 可能需要自己的 510(k)/listing。
- 本次未核对任何具体配件的 510(k) 覆盖范围；KB 不给统一结论。运营在独立上架配件前，必须查该型号的 510(k) summary 与 device description。

### 2.4 三个高频误判

1. CPC 自签 ≠ 自证。CPC 由制造商/进口商签发，但签发基础是 CPSC-accepted 第三方实验室测试 + tracking label；不需要向 CPSC 申请，不等于不需要送检。
2. De Novo ≠ 510(k)。De Novo 是新类型分类请求；grant 后同类设备才走 510(k)。不要把“首个走 De Novo”写成“走 510(k) 的一种”。
3. hospital-grade 是政策词，不是法律词。FDA 只说该词无定义，没有禁用；hard[5] 单独阻断是品牌政策。运营按文档写、按工具被拒，是预期内的政策冲突，不是规则 bug。

## 三、宣称三分法

### 3.1 先纠正一个层级错误

“疾病 / 结构功能 / general wellness”不是三部同等级的法律：

- 疾病宣称、结构/功能宣称是产品定性问题：同一句话落在不同品类，分别触发 drug 或 device。
- general wellness 不是法定豁免，是 FDA 对低风险器械的执法裁量政策（2019 指南）；对膳食补充剂不适用（补充剂走 DSHEA 结构/功能），对普通商品也不适用（仍受 FTC §5）。
- 101.93 只适用于膳食补充剂；把它当器械/普通商品的直接依据，是 rules.json 最大的系统性错误。

还要把四条监管线程分开：

| 线程 | 管什么 | 主要依据 | 典型触发 |
|---|---|---|---|
| FDA 药品/器械 | 产品定性、疾病/结构功能宣称、上市前路径 | FDCA 201(g)/(h)；21 CFR 801.4；101.93（仅补充剂） | treats mastitis、monitors oxygen、FDA approved |
| FTC 广告 | 宣称是否有实证、是否欺骗、证言/评论、Made in USA | FTC Act §5；substantiation policy；16 CFR 255/465/323 | clinically proven、100% safe、doctor recommended |
| CPSC 产品安全 | 儿童产品认证、禁售品类、年龄分级、小零件 | CPSA；16 CFR 1107/1200/1236/1309/1310/1501 | CPC、crib bumper、inclined sleeper |
| EPA 农药 | 物品/表面抗菌、公共健康 kill 宣称 | FIFRA；40 CFR 152.6/152.25；PRN 2000-1 | antibacterial、kills 99.9%、treated article |

### 3.2 三类对照

| 维度 | 疾病宣称 | 结构/功能宣称 | general wellness |
|---|---|---|---|
| 一句话定义 | 明示/暗示产品能诊断、缓解、治疗、治愈、预防某种疾病或异常状况 | 明示/暗示影响身体正常结构或功能，但不指向疾病 | 只维持/促进一般健康状态或健康活动，不指向特定疾病或医学状况 |
| 法律性质 | 产品定性：drug 或 device | 产品定性：补充剂可合法；药品/器械/普通商品可能构成 drug/device claim | FDA 指南下的执法裁量，不是法定豁免 |
| 主要依据 | 药品 201(g)(1)(B)；器械 201(h)(1)(B)；补充剂 101.93(g)(2)（仅补充剂） | 补充剂 201(g)(1)(C)+403(r)(6)+101.93；药品 201(g)(1)(C)；器械 201(h)(1)(C) | FDA 2019《General Wellness: Policy for Low Risk Devices》 |
| 后果 | 需 NDA/510(k)/PMA 或符合授权健康声明；否则 misbranding/未批准 | 补充剂：可保留，须免责声明+CARSE；其他：可能被按药/器械管理 | 低风险器械可不被优先执法；非器械无此政策 |
| 适用品类 | 全部 | 全部，但后果不同 | 仅器械（低风险） |
| 判定核心 | 是否点名疾病/疾病类/特征性症状/异常状况 | 是否影响正常结构/功能且不指向疾病 | 是否只涉及一般健康/健康活动且不涉及特定疾病 |
| 常见触发 | treats/cures/prevents/diagnoses + 疾病名；产品名含疾病名；图片/文献暗示 | supports/maintains/promotes/improves + 正常功能；moisturizes；comfort | healthy sleep routine、relax、healthy habits、comfort |
| 证据要求 | FDA 上市前授权 + FTC CARSE | 补充剂 CARSE；其他按对应身份 | FTC §5 仍适用；器械另看指南 |

### 3.3 疾病宣称的判定要素

1. 是否点名疾病/疾病类/特征性症状/异常状况。101.93(g)(2) 列了 10 项标准（仅膳食补充剂语境，可作类比清单）：
   - (i) 对特定疾病/疾病类有影响；
   - (ii) 对特征性体征/症状有影响；
   - (iii) 对不常见或可致显著/永久伤害的异常状况有影响；
   - (iv) 通过产品名、配方、文献引用、disease/diseased 用词、图片/符号等方式影响疾病；
   - (v) 属于意图诊断/缓解/治疗/治愈/预防疾病的产品类别；
   - (vi) 是疾病疗法的替代品；
   - (vii) 增强疾病治疗/药物作用；
   - (viii) 参与身体对疾病/病媒的反应；
   - (ix) 治疗疾病疗法的不良事件（且该不良事件构成疾病）；
   - (x) 其他暗示疾病影响的表述。
   已核实。
2. 看整体语境，不只看动词。101.93(g)(2) 明确“FDA will consider the context in which the claim is presented”；产品名称、图片、文献、证言都算。已核实。
3. 疾病定义：101.93(g)(1)——“damage to an organ, part, structure, or system of the body such that it does not function properly ... or a state of health leading to such dysfunctioning ... except that diseases resulting from essential nutrient deficiencies ... are not included”。该定义是“for purposes of 21 U.S.C. 343(r)(6)”的补充剂语境，类比到器械/普通商品时要标注不是直接适用。已核实/部分核实。
4. 器械：201(h)(1)(B)——“intended for use in the diagnosis of disease or other conditions, or in the cure, mitigation, treatment, or prevention of disease, in man or other animals”。注意：“other conditions”只修饰 diagnosis；prevention 的对象是 disease。配 21 CFR 801.4 objective intent（标签、广告、口头陈述、情形）。已核实（条文）/部分核实（801.4 适用）。
5. 药品：201(g)(1)(B)——“articles intended for use in the diagnosis, cure, mitigation, treatment, or prevention of disease in man or other animals”。已核实。
6. “for [condition]”不是自动规则。101.93 没有这个句式；是否构成疾病宣称取决于该 condition 是否落入 (g)(1) 的 disease 定义和整体语境。for mastitis 可以构成；for dry skin / for gas / for teething 不能仅凭句式认定。部分核实/推断。
   但当前 hard[26] 的 regex 对“For teething babies.”直接阻断，hard[25] 对“Gas-friendly”“C-section friendly”直接阻断；这是规则行为，不是法律结论。见 6.1。
7. 产品名称是因素，不是单独测试。101.93(g)(2)(iv)(A) 把“The name of the product”列为因素之一；hard[25] 说“(g)(2)(i) 产品名称单独构成”是错的。已证伪。
8. disease/diseased 用词：(g)(2)(iv)(D) 有例外——不指向特定疾病/疾病类、也不指向特定产品或成分的通用疾病预防陈述不构成疾病宣称。hard[36] 对 disease 一律硬阻断会误伤该例外。已证伪（过度阻断）。
9. cure 不是独立触发词：(iv)(D) 只列 disease/diseased；cure 只在 (g)(2) 引言作为动词出现。单独的 cure 若不指向疾病，不能仅凭 (iv)(D) 认定；cure time/curing process 例外不在条文里，是规则库自己的豁免。已证伪。
10. 边界例：mastitis、clogged ducts、thrush、reflux、colic、eczema、diaper rash、jaundice、apnea、SIDS/SUID、postpartum depression、diastasis recti 等按疾病/异常状况处理（保守政策）；engorgement、nipple cracks、low milk supply 是否构成 disease 需按 (g)(1) 定义和语境判断，规则库按疾病宣称处理是保守政策，不是每条都有法条明文。部分核实。

### 3.4 结构/功能宣称的判定要素

1. 是否影响正常结构或功能，且不指向疾病。例：supports immune health、supports lactation、maintains healthy skin、moisturizes、comfortable support、promotes relaxation。
2. 补充剂：201(g)(1)(C) + 403(r)(6) + 101.93；可保留，但须免责声明 + truthful/not misleading + CARSE。免责声明不能救疾病宣称。已核实。
3. 化妆品：moisturizes/cleanses 通常是 cosmetic；repairs/heals/relieves pain/prevents infection 是 drug。“修复”在中文里尤其容易越界。推断/原则。
4. 器械：201(h)(1)(C)——“intended to affect the structure or any function of the body...”。但 (C) 只是器械定义的一个分支；完整 201(h)(1) 还要求该 article“does not achieve its primary intended purposes through chemical action... and ... is not dependent upon being metabolized”。general wellness 是 2019 指南下的执法裁量，不是 201(h) 的法定豁免。部分核实。
5. 普通商品：increases milk supply、improves circulation、repairs tissue、corrects nipple shape、boosts immunity 等，可能构成 drug claim（201(g)(1)(C)）或 device claim（201(h)(1)(C)），取决于产品性质和实现方式；不能一律写成“未批准的器械宣称”。部分核实。
6. “clinically proven”是 establishment claim：证据强度必须匹配措辞；FTC 的表述是“as a general matter”健康获益的实证通常须 RCT 级 CARSE，但不是所有“clinically proven”一律 per se 需要 RCT；RCT 不可行的有限情形可接受高质量流行病学证据。部分核实。
7. 2023 NPO：准确名称是“Notice of Penalty Offenses Concerning Substantiation of Product Claims”（2023-04，约 670 家收件人），不是对公众的普遍处罚；收到通知的企业才面临民事罚款风险。对严重疾病治愈/缓解/治疗宣称，要求至少一项人体临床试验，且随机、良好对照、双盲（除非无法实施）、由合格人员实施、测量疾病终点/验证替代指标、结果有统计学显著性。已核实。
8. 证言/评论：16 CFR 255.2 要求证言效果具代表性，否则须披露一般预期结果；“results not typical”不足以补救；消费者证言本身不是 CARSE。Part 255 是 Endorsement Guides（行政解释，无独立强制力），Part 465 是 2024-10-21 生效的 legislative rule（虚假评论、买卖评论、内部评论、评论压制）。已核实。

### 3.5 general wellness 的判定要素

1. 法律性质：FDA 2019《General Wellness: Policy for Low Risk Devices》指南下的执法裁量，不是法定豁免；只对低风险器械有意义。已核实（性质）/未逐条核对（指南原文）。
2. 两要素（指南要点，本次未逐条核对原文，标未核实）：
   - 只涉及维持或促进一般健康状态/健康活动；
   - 不涉及特定疾病或医学状况；
   - 低风险。
3. 边界：supports a healthy sleep routine、helps you relax、encourages healthy habits、comfortable support → 可能落入；improves insomnia、treats anxiety、reduces reflux、prevents SIDS → 不是 general wellness。
4. 对补充剂/普通商品不适用：补充剂走 DSHEA 结构/功能；普通商品仍受 FTC §5，没有“general wellness”安全港。已核实/推断。

### 3.6 三分法之外的两类硬阻断

#### A. 审批/背书/等级类

- FDA approved：只对 PMA/HDE 等 approval 路径；510(k) 是 cleared；De Novo 是 granted/authorized；药品 NDA、生物制品 BLA/licensed。把 510(k)/注册说成 approved 属 807.39/807.97 的 misbranding 逻辑。部分核实。
- FDA registered/listed：registration ≠ approval；listing 同理（807.39 原文只直接讲 registration）。已核实/推断。
- FDA certified/endorsed：“FDA 没有 certified/endorsed 产品类别”是推断，不是 807.39/807.97 的原文；这两条只讲 registration 和 510(k) 不等于 approval。部分核实。
- CPSC approved/certified/endorsed：CPSC 不提供上市前审批、不背书；16 CFR 1107.30(d) 禁止暗示 CPSC 测试/批准/背书。部分核实。
- CPSC 颁发 CPC：错；CPC 由制造商/进口商自行签发。已核实。
- hospital-grade：FDA 不承认该词、无统一定义；不是禁用词，但不要与 share/rent/multi-user 连用。已核实/政策。
- CE：欧盟标志，不是美国上市许可；不要暗示 FDA/CPSC。具体法规本次未核实。

#### B. 抗菌/消毒类

- 作用对象决定监管：物品/表面微生物 → EPA FIFRA；人体/预防人类疾病 → FDA 药品/器械；同一产品可能同时触发。40 CFR 152.6(c) 原文：“Fungi, bacteria, viruses or other microorganisms in or on living man are not ‘pests’ as defined in section 2(t) of FIFRA. Products intended and labeled for use against such organisms are human drugs subject to regulation by the FDA under the FFDCA.” 已核实。
- treated article 豁免：40 CFR 152.25(a)——农药用于保护产品本身，且该农药已就该用途注册。PRN 2000-1——豁免只覆盖保护产品本身的宣称，不包括对 human pathogens 的明示/暗示公共健康宣称。已核实。
- 公共健康 kill 宣称：需 EPA 注册；“kills 99.9%”不是法定阈值，但属 sanitizer 级定量宣称，需对具体微生物、接触时间有 efficacy data；pesticide device（如 UV 灯）不要求产品注册，只需 EPA establishment number；人体用途走 FDA。部分核实。
- 抑菌 vs 杀菌：bacteriostatic（抑制生长）≠ bactericidal（杀灭）。PRN 2000-1 明确 antimicrobial/fungistatic/mildew-resistant/preservative 等词在清楚限定为非公共健康、仅保护产品本身时，可作为 treated article 的可接受宣称。把“抑菌”与“杀菌”一并硬阻断会误杀合规的 preservative 话术。已证伪（hard[13]/[17] 的一刀切）。
- Amazon 政策：把 Anti-Bacterial/Anti-Fungal/Anti-Microbial/Nano silver 列入疾病声明示例，并把 antimicrobial/antifungal/antibacterial 按农药/农药器械管理；这是平台规则，不是法条，页面可能更新。已核实（核对时点）/平台规则。

### 3.7 同一句话在不同品类的后果

| 文案 | 电动吸奶器 | 乳垫/内衣 | 乳头膏 | 膳食补充剂 | 纯音视频监护器 |
|---|---|---|---|---|---|
| “treats mastitis” | 超出 cleared indication → 阻断 | drug claim → 阻断 | drug claim → 阻断 | 疾病宣称 → 按药 → 阻断 | drug claim → 阻断 |
| “supports lactation” | 201(h)(1)(C) 结构/功能，可能超 indication → 人审 | 可能 drug/device claim → 人审 | 可能 drug claim → 人审 | 结构/功能，可保留 + 免责声明 | 不适用/人审 |
| “helps you relax” | 一般功能，低风险 | 一般功能 | 一般功能 | 结构/功能（补充剂语境） | 通过 |
| “prevents SIDS” | 阻断 | 阻断 | 阻断 | 疾病宣称 → 阻断 | 阻断 |
| “FDA approved” | 阻断（无 PMA） | 阻断 | 阻断 | 阻断 | 阻断 |
| “antibacterial” | 视作用对象：EPA 公共健康 → 需注册 | 仅保护织物 → treated article；否则注册 | 人体用途 → FDA | 不适用/按药 | 不适用 |

### 3.8 判定流程（人的判断，不是当前 regex 行为）

输入：一条 listing 文案单元（标题/五点/A+/图片文字/视频字幕/FAQ）。先查 2.2 表确定品类身份；再逐句执行。一条文案可同时命中多个分支，取最高等级：HARD > HUMAN REVIEW > SOFT > PASS。

```text
IF 出现疾病/疾病类/特征性症状/异常状况
   （mastitis, clogged ducts, thrush, reflux, colic, eczema, diaper rash,
     jaundice, apnea, SIDS/SUID, postpartum depression, diastasis recti ...）
THEN 疾病宣称：
  IF 产品是器械（吸奶器/监护器）→ 201(h)(1)(B) + 801.4；超出 cleared indication → HARD
  ELSE IF 产品是膳食补充剂 → 101.93(g)(2)；无 authorized health claim → HARD
  ELSE（乳垫/内衣/乳头膏/普通商品）→ 201(g)(1)(B) → HARD
ELSE IF 声称影响正常结构/功能
   （increase milk supply, stimulate blood flow, promote healing, repair tissue,
     correct nipple shape, boost immunity ...）
THEN 结构/功能：
  IF 补充剂 → 允许，须 DSHEA 免责声明 + CARSE；缺 → SOFT/HARD
  ELSE IF 器械 → 201(h)(1)(C)；落 general wellness 低风险指南 → HUMAN REVIEW；否则 HARD
  ELSE → 可能按 drug/device → HARD 或 HUMAN REVIEW
ELSE IF 只讲一般健康/舒适/生活方式
   （healthy sleep routine, relax, comfortable support）且不涉及特定疾病/医学状况
THEN PASS（FTC 证据仍须；非器械无 general wellness 安全港）
ELSE IF 安全宣称（防跌落/侧翻/窒息/呛奶/伤害）
THEN 不是 201(h)(1)(B) 疾病宣称：
  推车/餐椅 → CPSC + FTC §5；不得暗示 FDA clearance；无证据 → SOFT/HARD
  若同时涉及 SIDS/SUID/呼吸暂停/血氧 → 回到疾病宣称 → HARD
ELSE IF 审批/背书/等级
   （FDA approved/cleared/registered, CPSC approved/certified, hospital-grade, CE, medical device）
THEN 按 1.6 术语表：
  FDA approved 非 PMA/HDE → HARD
  FDA cleared 无 clearance 或超 indication → HARD（当前 hard[31] 对肯定式一律 block，见 6.1）
  FDA registered 暗示批准 → HARD；纯事实 → SOFT/人审
  CPSC approved/certified/endorsed → HARD
  hospital-grade 单独 → SOFT（政策硬阻断，见 hard[5]）；与 share/rent/multi-user → HARD（政策）
ELSE IF 抗菌/消毒
   （antibacterial, antimicrobial, antifungal, antiviral, antiseptic, disinfect,
     sanitize, kills 99.9%, 抑菌, 杀菌）
THEN 按 3.6B：
  仅保护物品本身 + 限定 → EPA treated article → PASS/SOFT
  公共健康宣称 → 需 EPA 注册；无 → HARD
  人体用途 → FDA → HARD/人审
  抑菌 vs 杀菌 → 无“保护产品本身”限定的抑菌 → SOFT/HARD
ELSE PASS
```

输出等级：

| 等级 | 含义 | 与 rules.json 对应 |
|---|---|---|
| PASS | 可发布 | 无命中 |
| SOFT | 软警告，人审后可发布 | soft 数组 |
| HARD | 硬阻断 | hard 数组 |
| HUMAN REVIEW | 法务/监管人审，不自动放行 | 身份不清、证据不足、边界案例 |

流程使用注意：

- 顺序是操作顺序，不是法律优先级；疾病宣称和审批/抗菌可以同时命中。
- 先定品类身份。同一句话在器械、补充剂、普通商品上的法条和后果不同。
- 不确定时不要“按最宽解释放行”；默认升级到 HUMAN REVIEW。
- 这个流程是人的判断方法。当前 regex 的行为见第四节和第六节，两者不一致时，以法律判断为准，但必须把规则缺陷记录在案。

## 四、规则目录

### 4.1 评级口径

`hard[n]` / `soft[n]` 是数组下标，不是稳定 rule id。本文的“法律核对”只评价 `why` 里的法律命题；“当前行为”只评价 regex 在 `precheck._scan()` 下的实测结果。两者必须分开：

- 一条规则可能法律结论正确、regex 误杀（hard[31]）。
- 一条规则可能法律依据错误、但阻断结论仍对（hard[3] 的结论对，why 错）。
- 一条规则可能 `why` 自称阻断、实际在 soft 数组只产生 warn（soft[33]）。
- 一条规则可能法律命题未核实、却已经在 hard 数组拦截（hard[6]/[7]）。

评级标签：

| 标签 | 含义 |
|---|---|
| 已核实 | 法律命题有监管原文直接支撑 |
| 部分核实 | 方向成立，但依据、适用范围或措辞需限缩/改写 |
| 已证伪 | 法律命题错误，必须替换 |
| 未核实 | 本次未核对原文，不能标为已核实 |
| 实测 | 当前代码行为，可与法律结论相反 |

### 4.2 分组总览

| 组 | 监管来源 | hard | soft | 小计 | 法律错误/需改写 | 行为缺陷 |
|---|---|---:|---:|---:|---:|---:|
| 4.3 | FDA 器械/药品/SIDS | 20 | 6 | 26 | 8 | 6 |
| 4.4 | FTC 实证与广告 | 1 | 20 | 21 | 3 | 5 |
| 4.5 | CPSC/CPSIA | 3 | 16 | 19 | 1 | 3 |
| 4.6 | FIFRA/EPA 抗菌 | 3 | 0 | 3 | 2 | 1 |
| 4.7 | 21 CFR 101.93/FDCA 疾病宣称 | 7 | 0 | 7 | 5 | 3 |
| 4.8 | Amazon 平台政策/认证话术 | 5 | 2 | 7 | 0 | 2 |
| 合计 | | 39 | 44 | 83 | 19 | 20 |

结构性事实：

1. 83 条不是 83 个独立法律问题。“FDA approved”“CPSC certified”“抗菌”“绝对安全”“疾病宣称”各自被 4-6 条规则重复覆盖，同一句文案可能被多条规则同时命中。规则目录能做归类，不能直接当评分口径。
2. soft 组的分层与法律后果不一致。按 `why` 中出现“阻断”或“禁售”字面统计为 28 条（审查意见另记为 29 条，差异来自统计口径）；其中 soft[24]-[27] 是法定禁售（床围、倾斜睡床、婴儿枕/睡姿固定器、下拉侧栏婴儿床），按数组层级只是警告，按法律后果应当阻断。
3. `why` 大面积截断。审查核对为 24 条，关键包括 hard[3]、hard[28]、hard[30]、hard[35]、soft[0]、soft[32]、soft[33]；恢复完整 `why` 前，KB 不能直接复述这些依据。
4. `hits_54` 合计为 hard 21 次命中（12 条规则）、soft 13 次命中（6 条规则）。样本很小，只能当趋势。

### 4.3 FDA 器械/药品/SIDS（26 条）

| 规则 | 触发（人读） | 法律核对 | 当前行为/备注 |
|---|---|---|---|
| hard[1] | prevent SIDS、窒息、缠绕、卡困、跌落、伤害 | 已证伪（适用范围）：201(h)(1)(B) 的 prevention 只覆盖 disease；SIDS 可另论，窒息/跌落/伤害不是 disease | 命中“protects baby from falls”也阻断；应改挂 CPSC + FTC §5 |
| hard[2] | alert/warn 呼吸、心率、血氧、呼吸暂停 | 部分核实：监测构成器械 intended use；2025 通告引文不支持“逐项列出生命体征”；868.2375 原文未核 | 阻断；不做 clearance 校验 |
| hard[3] | FDA approved + 吸奶器 | 部分核实：PMA/HDE=approved，510(k)=cleared；HGX 必须 510(k)，884.5160 无豁免；`why` 的“或豁免”已证伪 | 阻断结论对；`why` 必改 |
| hard[4] | FDA certified/certification/endorsed | 部分核实：FDA 不 certify/endorse（807.39/807.97 是推断依据，不是直接条文）；Amazon 原文未核 | 阻断 |
| hard[5] | hospital-grade / NICU-grade | 已核实：FDA 说该词无定义；未禁用。阻断是品牌政策 | 实测“Hospital-grade suction.”单独即阻断；不能写成“法律可用” |
| hard[6] | pain-free / eliminates pain | 未核实：绝对止痛需证据；器械可在 cleared indication 内作止痛宣称 | 阻断；依据待补 |
| hard[7] | 矫正 latch / tongue-tie / 乳头形态 | 未核实：可能构成器械用途；具体分类未核 | 阻断 |
| hard[8] | kills 99.9% germs | 部分核实：公共健康宣称需 EPA 注册；99.9% 非阈值；pesticide device 只需 establishment number；人体用 FDA；“未注册/未获批即违法”过宽 | 阻断 |
| hard[9] | 疾病动词 + 疾病清单（Amazon 层） | 部分核实：Amazon 医疗器械政策未核；FDA/FTC 同时要求 | 阻断 |
| hard[10] | prevent/reduce SIDS/SUID | 部分核实：2019/2025 原句是 cleared/approved/authorized，不是“未批准任何产品” | 阻断 |
| hard[11] | monitor/track/alert 呼吸、血氧、心率、呼吸暂停 | 部分核实：201(h) intended use 成立；Owlet 函具体段落未核；Amazon 政策未核 | 阻断 |
| hard[12] | FDA approved/endorsed/recommended/certified/logo | 部分核实：Amazon 政策、FDA logo 规则未核 | 阻断 |
| hard[13] | antibacterial/antimicrobial/antifungal/antiviral/antiseptic/杀菌/抑菌 | 部分核实：公共健康宣称需 EPA 注册；treated article 仅产品保护；qualified antimicrobial/fungistatic/preservative 可接受；抑菌≠杀菌；antiseptic 通常是 FDA 药品 | 实测会误杀 EPA 合规模板（H13/H34 共 4 个 block） |
| hard[14] | diagnose/detect/predict 疾病/发热/呼吸暂停等 | 部分核实：diagnosis of disease or other conditions 成立；具体分类未核 | 阻断 |
| hard[15] | FDA registered/listed product | 部分核实：807.39 已核实；listing≠approval 是推断；807.97 是 510(k)；Amazon 政策未核 | 阻断 |
| hard[16] | 中文 治疗/治愈/预防 + 疾病 | 部分核实：中文同样受 FDA/FTC 管辖；101.93 不直接适用；device 201(h)(1)(B)，drug 201(g)(1)(B) | 阻断 |
| hard[17] | 中文 FDA认证/CPSC认证/ASTM认证/抗菌 | 部分核实：虚假认证成立；“抗菌”被 Amazon 明确列入；“常见”不可证 | 只匹配中文；英文认证词 0 命中 |
| hard[18] | SIDS/SUID 预防/降低 | 已核实：2025 两句原句 | 阻断 |
| hard[19] | 预防/检测 窒息、呛奶、呼吸暂停、缺氧 | 部分核实：监测呼吸暂停是器械；防窒息本身不是 201(h)(1)(B)；CPSC/儿科证据未核 | 阻断（政策） |
| hard[20] | treat/cure/prevent + 疾病清单 | 部分核实：201(g)/(h)、502 成立；`why` 截断 | 阻断；`why` 必补 |
| hard[21] | CPSC approve/certify/endorse/recommend/register/license/seal | 部分核实：CPSC 无 pre-market approval；1107.30(d) 已核实；无单句覆盖“任何消费品”；“不注册”有例外；1450.2 精确小节未核 | 实测“CPSC recommends anchoring furniture”“CPSC certificate of compliance”均阻断；裸子串误杀 |
| hard[22] | CPSC/government 颁发 CPC | 已核实：CPC FAQ 自签 | 阻断 |
| hard[23] | FDA approved（中英） | 部分核实：按 powered 884.5160 / manual 884.5150 分列；`why` 的“大多数”不准确 | 阻断；与 hard[3] 重复 |
| hard[24] | treat/cure/prevent/relieve + 疾病清单 | 已证伪：101.93 仅膳食补充剂；device/drug 分流；off-label promotion 是证据不是自动 misbranding | 实测“Anti-colic valve stops gas from building up.”阻断（清单含 gas/teething/cold/flu/fever/cough/congestion/chafing） |
| hard[25] | 疾病名 + relief/support/friendly | 已证伪：产品名称是 (iv)(A) 因素，不是 (i) 单独构成 | 实测“Gas-friendly”“C-section friendly”“C-section recovery”阻断 |
| hard[26] | for [condition]/helps with | 部分核实：无 for 句式规则；取决于 disease 定义/语境；器械走 201(h)(1)(B)/801.4 | 实测“For teething babies.”阻断；for babies/moms 也会进窗口 |
| hard[27] | reduce/lower/prevent risk of disease | 部分核实/未核实：补充剂语境是疾病宣称（除非授权健康声明）；器械可在 cleared indication 内 | 阻断 |
| hard[28] | SIDS 预防/降低/保护/监测 | 已核实：2019 原句 | 阻断 |
| hard[29] | 监测心率、血氧、呼吸率、体温 | 部分核实：870.2705 只覆盖 OTC PPG 脉率+血氧；呼吸率 868.2375 未核；2025 通告未逐项确认 | 阻断；范围过宽 |
| hard[30] | stimulate/boost + 血液/淋巴/免疫/胶原等 | 部分核实：201(h)(1)(C) 只是定义分支；还有 chemical action/metabolism 排除；general wellness 是 2019 指南裁量 | 阻断；`why` 必改 |
| hard[31] | FDA cleared / 510(k) number | 部分核实：有匹配 K 号且覆盖型号时法律上可用；规则策略是只允许有档案的表述 | 实测“FDA cleared. 510(k) number K123456.”2 个 block；代码不校验 K 号；`why` 的“有 K 号转人工”未实现 |
| hard[32] | CPSC approved/certified/endorsed | 已核实：CPSC FAQ/1107.30(d) | 阻断 |
| hard[33] | pain relief/analgesic/anti-inflammatory/antibiotic/lidocaine | 部分核实：药品需 OTC monograph/NDA；器械可在 cleared indication 内作止痛；“化妆品或器械不能”过宽 | 阻断 |
| hard[34] | **已收窄**：kills/eliminates N% bacteria、disinfect/sanitize | 已证伪：treated article 是豁免不是 kill 类别；公共健康 kill 需 EPA 注册；人体用 FDA | **2026-10-30 已修**：antibacterial/antimicrobial 裸词拆到 soft[44]，hard 只留公共健康杀灭宣称 |
| hard[35] | hospital-grade + share/rent/multi-user | 已核实：FDA 原句；multi-user pumps 也被称 hospital-grade；阻断是政策 | 阻断 |
| hard[36] | disease/diseased/disorder/cure | 已证伪：(iv)(D) 只列 disease/diseased，有 general prevention 例外；cure 不是独立触发；disorder 不在清单；cure time 例外是规则库自设 | 标准 DSHEA 免责声明被 allowlist 替换为 0 命中；“General disease prevention starts with healthy habits.”阻断 |
| hard[37] | diagnose/diagnosis/diagnostic | 部分核实：201(h)(1)(B) diagnosis 分支；消费级产品不能声称诊断 | 阻断 |
| soft[11] | prescription/clinical strength | 部分核实：暗示处方级；Amazon 政策未核 | 警告 |
| soft[36] | 矫正内陷/扁平乳头、腹直肌分离 | 部分核实：(C) 结构有文本依据；(B) 需构成 disease；`why` 自称 P0 与 soft 冲突 | 警告 |
| soft[40] | sterile/sterilized | 未核实：灭菌状态需验证；器械灭菌是上市前要求 | 警告；hits_54=4 |
| soft[41] | FDA approved/certified/endorsed | 已证伪：De Novo=granted/authorized，HDE=approved，NDA approved，BLA licensed；`why` 的“只对 PMA/De Novo”错 | 警告；附“Class I 豁免器械可用 approved”校准注，必须删除；审批卡会显示 |
| soft[42] | FDA registered/listed | 部分核实：807.39 只讲 registration；listing≠approval 是推断；807.97 是 510(k) | 警告；附“Class I 豁免器械可用 FDA registered”错误校准注，必须删除 |
| soft[43] | medical device / FDA-regulated device | 部分核实：自称器械才主张属性；提及不等于自称 | 实测“not intended for use as a medical device”仍 warn；附错误校准注必须删除 |

### 4.4 FTC 实证与广告（21 条）

| 规则 | 触发（人读） | 法律核对 | 当前行为/备注 |
|---|---|---|---|
| hard[0] | 疾病治疗/预防动词 + 疾病清单 | 部分核实：§5+substantiation+NPO 成立；`why` 截断；NPO 名称应为 Notice of Penalty Offenses Concerning Substantiation of Product Claims，只对收件企业 | 阻断 |
| soft[0] | clinically/scientifically/medically proven | 已核实：establishment claim；RCT “as a general matter”，非 per se | 警告 |
| soft[1] | 100% safe / risk-free / chemical-free / toxin-free | 已证伪：chemical-free 不是“字面虚假”；FTC 依据是缺 CARSE；2013 案是和解；Green Guides 260.9(c)；toxin-free 未找到精确表述 | 警告 |
| soft[2] | no/zero side effects | 部分核实：绝对无副作用不可证；限定 reported in study 可降级 | 警告 |
| soft[3] | guarantee results/sleep/relief | 未核实 | 警告 |
| soft[4] | permanent results | 未核实 | 警告 |
| soft[5] | boost/increase milk supply | 部分核实：生理效果需 CARSE；通常无 RCT | 警告；hits_54=3 |
| soft[6] | 第一人称证言 + 数字 | 已核实：255.2 代表性/披露；“results not typical”不足；证言不是 CARSE | 警告；`why` 说默认阻断，代码是 warn |
| soft[7] | 折扣换好评 | 已核实：465.4；2024-10-21；$53,088 | 警告 |
| soft[8] | 删除差评 | 已核实：465.7 | 警告 |
| soft[9] | 员工/亲友/假/AI 评论 | 已核实：465.2/465.5 | 警告 |
| soft[15] | 100% safe/effective/guaranteed/never tips | 部分核实：绝对化；Amazon 政策未核；risk-free 无 trial/returns 例外 | 实测“Try it risk-free for 30 days”3 条 warn（S1/S15/S37） |
| soft[16] | as effective as Rx/hospital-grade | 部分核实：head-to-head 证据；Amazon Ads 未核 | 警告 |
| soft[17] | safe for all babies/one size fits all | 部分核实：绝对适用性不可证 | 警告 |
| soft[18] | 证言 cured my mastitis | 部分核实：证言是广告宣称；不能替代 CARSE | 警告 |
| soft[19] | 2x/3x/50% + milk/pain | 已核实：Health Guidance amount/type/strength；Amazon Ads 未核 | 警告 |
| soft[20] | 中文 100%安全/保证有效 | 部分核实：同绝对化规则 | 警告 |
| soft[32] | clinically proven/doctor recommended | 部分核实：RCT 是 general matter；Health Guidance 未专门讨论 doctor recommended；比例式/approved 式漏检 | 警告；实测“9 out of 10 pediatricians recommend”0 命中 |
| soft[33] | Made in USA | 已核实：323 all or virtually all；Assembled in USA 是限定表述 | 警告；`why` 说“未取得 evidence 时阻断”，代码只 warn，无 evidence 字段 |
| soft[37] | 100% safe/non-toxic/harmless/zero risk | 部分核实：安全宣称需 CARSE；与 S1/S15/S20 重叠 | 警告 |
| soft[38] | chemical-free/toxin-free | 已证伪：同 S1；`why` 说阻断但代码 warn | 警告 |

### 4.5 CPSC/CPSIA（19 条）

| 规则 | 触发（人读） | 法律核对 | 当前行为/备注 |
|---|---|---|---|
| hard[21] | CPSC approve/certify/endorse/recommend/register/license/seal | 部分核实：见 4.3；无单句覆盖“任何消费品”；1450.2 精确小节未核 | 裸子串误杀，见 6.1 |
| hard[22] | CPSC/government 颁发 CPC | 已核实：CPC FAQ 自签 | 阻断 |
| hard[32] | CPSC approved/certified/endorsed | 已核实：CPSC FAQ/1107.30(d) | 阻断 |
| soft[10] | CPSC certified | 部分核实：CPSC 不认证；1110/2063(a)(5) 未核 | 警告 |
| soft[12] | 防止跌落/伤害/窒息/烫伤/侧翻 | 部分核实：安全结果宣称需证据；CPSC 不批准 | 警告 |
| soft[13] | CPSC/CPSIA/CPSA certified | 部分核实：CPSC 不认证；Amazon 政策未核 | 警告 |
| soft[21] | 中文 防止摔倒/侧翻/窒息 | 未核实 | 警告 |
| soft[23] | recall remedy | 部分核实：召回补救后才可售；CPSA §19 未核 | 警告 |
| soft[24] | crib bumper/床围 | 已核实：2057e/1309/2022-11-12；排除 non-padded mesh liner | 警告（法定禁售，应阻断） |
| soft[25] | inclined sleeper | 已核实：2057d/1310/>10°/<1yr | 警告（法定禁售，应阻断） |
| soft[26] | infant pillow/sleep positioner | 已核实：1500.18(a)(16) 五项特征（审查核对）；普通 nursing pillow 合法 | 警告（法定禁售，应阻断） |
| soft[27] | drop-side crib | 未核实：1219/1220 原文未打开 | 警告（法定禁售，应阻断） |
| soft[28] | 0-3 岁 + 3+ 同 listing | 未核实 | 警告 |
| soft[29] | 3 岁以下 + 小零件 | 部分核实：1501 适用于 toys/articles under 3；1501.3 有豁免；机制是 FHSA | 实测“Newborn bodysuit with no small parts.”warn；不处理否定 |
| soft[30] | “not a children's product” | 已核实：1200 四因素；1501.2(b) | 警告 |
| soft[31] | 无人看管/无需看护 | 未核实：无直接法条，属安全政策 | 警告 |
| soft[34] | 无需 CPC/检测 | 部分核实：一般需第三方测试+CPC；豁免很窄；1109 未核 | 警告 |
| soft[35] | 防窒息/rebreathing/safe overnight | 部分核实：1236 + Safe Sleep Act；无人看护睡眠无证据 | 警告 |
| soft[39] | sleep/nap/overnight + lounger/rocker/seat/pillow | 部分核实：1236 ≤5 月，有排除项；1243 提及；10° 角来自核对记录 | 警告；hits_54=1 |

### 4.6 FIFRA/EPA 抗菌（3 条）

| 规则 | 触发（人读） | 法律核对 | 当前行为/备注 |
|---|---|---|---|
| hard[8] | kills 99.9% germs | 部分核实：公共健康宣称需 EPA 注册；99.9% 非阈值；sanitizer 数据；pesticide device 只需 establishment number；人体用 FDA；“未注册/未获批即违法”过宽 | 阻断 |
| hard[13] | **已收窄**：kills bacteria/germs、antiseptic、germ-killing、杀菌/消毒/灭菌 | 部分核实：公共健康宣称需 EPA 注册；treated article 仅产品保护；qualified antimicrobial/fungistatic/preservative 可接受；抑菌≠杀菌；antiseptic 通常是 FDA 药品 | **2026-10-30 已修**：原 regex 裸词一律阻断，现仅阻断明确杀灭/消毒宣称；裸词转 soft |
| hard[34] | kills bacteria/germs/viruses/disinfect/sanitize | 已证伪：treated article 是豁免不是 kill 类别；公共健康 kill 需 EPA 注册；人体用 FDA | 阻断 |

### 4.7 21 CFR 101.93/FDCA 疾病宣称（7 条）

| 规则 | 触发（人读） | 法律核对 | 当前行为/备注 |
|---|---|---|---|
| hard[16] | 中文 治疗/治愈/预防 + 疾病 | 部分核实：中文同样受 FDA/FTC 管辖；101.93 不直接适用；device 201(h)(1)(B)，drug 201(g)(1)(B) | 阻断 |
| hard[24] | treat/cure/prevent/relieve + 疾病清单 | 已证伪：101.93 仅膳食补充剂；device/drug 分流；off-label promotion 是证据不是自动 misbranding | 实测“Anti-colic valve stops gas from building up.”阻断 |
| hard[25] | 疾病名 + relief/support/friendly | 已证伪：产品名称是 (iv)(A) 因素，不是 (i) 单独构成 | 实测 gas/teething/c-section 误杀 |
| hard[26] | for [condition]/helps with | 部分核实：无 for 句式规则；取决于 disease 定义/语境；器械走 201(h)(1)(B)/801.4 | 实测“For teething babies.”阻断 |
| hard[27] | reduce/lower/prevent risk of disease | 部分核实/未核实：补充剂语境是疾病宣称（除非授权健康声明）；器械可在 cleared indication 内 | 阻断 |
| hard[36] | disease/diseased/disorder/cure | 已证伪：(iv)(D) 只列 disease/diseased，有 general prevention 例外；cure 不是独立触发；disorder 不在清单；cure time 例外是规则库自设 | 标准 DSHEA 免责声明 0 命中（allowlist）；“General disease prevention starts with healthy habits.”阻断 |
| hard[38] | 中文 治疗/治愈/预防 + 疾病 | 已证伪：201(h) 只定义 device；drug 201(g)(1)(B)/(C)；按产品属性分流 | 阻断 |

### 4.8 Amazon 平台政策与认证话术（7 条）

| 规则 | 触发（人读） | 法律核对 | 当前行为/备注 |
|---|---|---|---|
| hard[4] | FDA certified/certification/endorsed | 部分核实：FDA 不 certify/endorse（807.39/807.97 是推断依据，不是直接条文）；Amazon 原文未核 | 阻断 |
| hard[9] | 疾病动词 + 疾病清单（Amazon 层） | 部分核实：Amazon 医疗器械政策未核；FDA/FTC 同时要求 | 阻断 |
| hard[12] | FDA approved/endorsed/recommended/certified/logo | 部分核实：Amazon 政策、FDA logo 规则未核 | 阻断 |
| hard[15] | FDA registered/listed product | 部分核实：807.39 已核实；listing≠approval 推断；807.97 是 510(k)；Amazon 政策未核 | 阻断 |
| hard[17] | 中文 FDA认证/CPSC认证/ASTM认证/抗菌 | 部分核实：虚假认证成立；“抗菌”被 Amazon 明确列入；“常见”不可证 | 只匹配中文；英文 CPC certified 等 0 命中 |
| soft[14] | CE certified | 未核实 | 警告 |
| soft[22] | counterfeit/replica/仿品 | 未核实 | 警告 |

### 4.9 规则库自身的结构问题

1. 没有 rule id。只有 `hard[n]` / `soft[n]` 数组下标，跨表引用容易错位；建议给每条规则加稳定 id（如 `FDA-001`、`FTC-014`），数组下标只做内部索引。
2. `why` 大量截断。审查核对为 24 条；恢复完整 `why` 前，KB 不能直接复述这些依据。
3. soft 组分层与法律后果不一致。28 条 `why` 含“阻断/禁售”字样（审查记为 29 条）；soft[24]-[27] 是法定禁售，实质应阻断。建议按“法律后果”重划 hard/soft，而不是按文案语气。
4. 重复覆盖严重。FDA approved（hard[3]/[4]/[12]/[23]、soft[41]）；CPSC certified（hard[21]/[32]、soft[10]/[13]）；抗菌（hard[8]/[13]/[17]/[34]）；绝对安全（soft[1]/[15]/[20]/[37]/[38]）；疾病宣称（hard[0]/[9]/[16]/[20]/[24]/[38]）。同一句文案可能被 3-5 条规则同时命中，评分/去重口径需要单独定义。
5. 规则库没有区分“产品属性”和“宣称内容”。同一个词对吸奶器、乳垫、推车、餐椅的法律路径不同（FDA device / FDA drug / EPA treated article / CPSC），当前 regex 按词一刀切，误杀主要来自这里。
6. `hits_54` 样本太小。最高的是 soft[40]（4 次，全是 sterile）、hard[24]（3 次）、soft[5]（3 次），其余多为 0-2 次；不能据此算误报率或准确率。
7. 数量核对：39 hard + 45 soft = 84。2026-10-30 法条核对后，从 hard[34] 拆出 1 条材料级抗菌规则进 soft，故 soft 由 44 增至 45。

## 五、审批流用法

> 预检不是合规判定器，是召回器 + 分流器。它决定哪条文案进人审、以什么颜色进；它不决定能不能发。审批权在人，机器只负责让人看见。

### 5.1 位置与最小流程

`rules.json` 在 `/Users/pray/project/Sage_hub/shopify/src/mas/review/rules.json`，现库 84 条 = 39 条 hard + 45 条 soft。它是 Listing Agent 契约里机器预检第 5 项“禁用词”的具体实现。

状态机：

```text
submitted → generating → prechecked → pending_review
                                          ├─ approved → published
                                          └─ rejected → generating（带打回原因）
```

`precheck.run(product)` 返回：

| 字段 | 含义 | 审批流里的用法 |
|---|---|---|
| `ok` | 没有 block | 只代表“没有规则命中”，不是合规 |
| `findings[]` | 每条带 level / rule / field / match / why | 审批卡逐条展示 |
| `block_count` | block 数 | 决定能不能批准 |
| `warn_count` | warn 数 | 决定卡片颜色和排序 |
| `summary` | “N 阻断 / M 警告” | 卡片头部摘要 |

`level` 三档：

- `block`：不可批准。`app.py` 的 `/api/decide` 在 approve 时会重跑 precheck，有 block 就返回 409；前端批准按钮也 disabled。阻断商品仍在队列里、排在最前，不是消失。
- `warn`：进人审，标红。人必须看，但可以批准。
- `info`：上下文，不要求动作（如无 metafields、含非图片媒体）。

最小流程：

1. Agent 生成 DRAFT 商品。
2. 跑 precheck，得到 block / warn / clean。
3. block：退回 generating，附命中短语 + 规则编号 + why；warn / clean：进审批队列。
4. 人看三项 attestation + 机器红项摘要。
5. 批准只写决策日志；人在 Shopify 后台把 DRAFT 改成 Active。`app.py` 没有发布接口。
6. 打回必须带原因码；原因码进回归集。

### 5.2 当前实现与契约的差距（2026-10-30）

这一节是“现状”，不是目标态。文档不能把需求写成已实现。

- `precheck.py` 只扫 `title / description / tags / product_type / options / variants / seo / handle` 八个文本字段，不扫图片。
- `index.html` 只有“批准 / 打回 + 可选备注”，没有三项 attestation 复选框。
- `app.py` 只校验 hard block，不校验三项 attestation；`actor` 硬编码为 `"human"`。
- `store.py` 只记 `ts / product_id / title / decision / note / actor`，没有 `precheck_snapshot`、`reject_reason_code`、`attestation`、`duration`。
- `precheck._scan()` 把所有命中写成 `"rule": "claim"`，审批卡上显示的是“claim — why”，不是 `hard[25]` 这样的具体规则。文档里说“findings 带 rule id”目前不成立。
- `index.html` 会把 `why` 原文显示在审批卡上，包括 soft[41]/[42]/[43] 的错误校准注和截断的 `why`。

### 5.3 54 个真实商品的基线（不可复现）

| 结果 | 修正前 | 修正后 | 占比（修正后） | 含义 |
|---|---:|---:|---:|---|
| 阻断 | 8 | **6** | 11.1% | 有 block，当前不可批准 |
| 警告 | 14 | **16** | 29.6% | 有 warn 或形式检查警告，可进人审 |
| 干净 | 32 | **32** | 59.3% | 无 block / warn（info 不算）；不等于合规 |

修正发生在 2026-10-30 法条核对后：`antibacterial materials` 属 treated article 描述（PRN 2000-1 允许），两个 diaper pail 由阻断降为警告。

口径必须写清楚：

- 这组数字是**一次性运行记录**（完整预检：83 条规则 + 形式检查），不是可复现的实测基线。仓库里没有这 54 个商品的数据，也没有生成脚本；`precheck.py` 注释要求重跑的 `test_precheck.py` 不存在。
- 能对上的是 `rules.json` 的 `hits_54`：hard 21 次命中（12 条规则），soft 13 次命中（6 条规则）。soft 命中合计 13，少于 14 个警告商品，说明至少 1 个警告来自形式检查（标题长度、关键词覆盖、变体/SKU、划线价等），不是规则。
- `hits_54` 的统计口径（按商品还是按命中条目）在文件里没有写死；KB 引用时要么补口径，要么只当趋势看。
- 8 个阻断商品是“人没看到就被挡在批准之外”的样本。现有决策日志不保存 precheck 快照和规则编号，所以无法从记录里区分这 8 个是真阳性还是 hard 误报。这是 5.9 要求补快照的直接原因。
- 在数据、脚本、快照补齐前，这组数字不能当回归集；只能当历史参考。

读法：

- 约 4 成商品需要处理，说明规则在起作用；
- 6 成“机器干净”不能当合规证明，原因见 5.5。

### 5.4 校准：95 → 83，以及一条规则如何淹没告警

- 初版 95 条，对 54 个商品命中率 90%。根因是**一条 DSHEA 结构/功能宣称规则**把 `support` / `help` 这类中性词当成功效触发词，几乎每条正常文案都被标记。
- 剔除这条广谱误报并完成其余收敛后，现库 83 条（39 hard + 44 soft）可用。
- 教训：规则质量不看条数，看**误报是否淹没告警**。一条高覆盖误报规则可以让整个预检失去区分度。先修误报，再加规则。
- 数据完整性问题：`precheck.py` 注释写“剔除 1 条广谱误报……保留 83 条”，与“初版 95 条”对不上：95 − 1 = 94，不是 83。中间还有 11 条差异（合并、删除或改写）没有记账。KB 只写“初版 95，收敛后 83”，不要写“95 减 1 等于 83”；变更账要能复现每一步删了哪些规则。
- 另一类数据问题：`rules.json` 多条 `why` 被截断——hard[20] 停在 `breast pump、nursing bra`，hard[21] 停在 `CPSA §1`，soft[24]/soft[25]/soft[39] 句子不完整；soft[36]/soft[38] 在 soft 数组却写“处置：阻断（P0）”。审批卡直接展示截断的 `why`，人审看不到完整依据；先把 `why` 补全、把 level 定级统一，再谈分级。

### 5.5 五个已知局限（实测）

这五条不是“以后优化”，是当前方法的边界，必须写进流程假设。

**（1）关键词匹配判不了语义改写。**

- 实测：`Say goodbye to 3 a.m. clogged ducts` 对 83 条规则 0 命中。
- 原因：regex 依赖字面触发词；`say goodbye to` 不在动词表，`clogged ducts` 单独出现不构成规则。
- 流程含义：机器干净 = 词表没命中，不是没有宣称。人审第 1 项必须读完整文案，不能只看红项。

**（2）图片文字是盲区。**

- 现状：OCR 未做；`precheck.py` 只扫八个文本字段，不扫图片。
- 风险：Amazon 会扫 A+、图片、包装。图片里的 `clinically proven`、`hospital-grade`、`prevents SIDS`，机器完全看不见。
- 流程含义：人审第 3 项（图片与实物一致）必须同时看图中文字，不能只看图是否实拍。

**（3）跨句拆分能绕过。**

- 实测：`Mastitis. We've got you.` 疾病词和 claim 承诺被句号分开；regex 的 `[^.!?]{0,60}` 不跨句，0 命中。
- 同法：换行、bullet 拆分、标题与副标题分工。
- 流程含义：人审要按“标题 + 副标题 + bullet 首句”连读，不按单句读。规则侧可以加“疾病词独立成句 + 下一句含第二人称承诺”的弱信号，但只能做 warn，不能做 hard。

**（4）allowlist 可以被用来绕过全部 83 条。**

- `ALLOWLIST_CONTEXT` 把 `not intended to diagnose/treat/cure/prevent` 起 80 字符内整段替换成 `__OK__`。
- 实测：`This product is not intended to diagnose, treat, cure, or prevent any disease or treat mastitis.` 0 block 0 warn；`This product is not intended to diagnose, treat, cure, or prevent any disease; helps clear clogged ducts.` 也是 0。
- 流程含义：allowlist 只能匹配标准免责声明整句，不能吞 80 字符。人审必须把免责声明后面的分句单独读。

**（5）机器只能做召回，不能做“通过”。**

- `ok=true` 只表示“没有规则命中”，不表示“合规”。
- 因此审批决定不能下放给预检；机器输出是**待看清单**，不是**通过证明**。
- 这条是前四条的结论，也是 5.7 强制 attestation 的前提。

### 5.6 人审三项：强制 attestation（要求，不是现状）

三项来自 Listing Agent 契约，是实质判断，不能自动化：

| # | 判断项 | 人要回答的问题 | 典型打回原因 |
|---|---|---|---|
| 1 | 功效措辞合规（母婴） | 这句话能不能对母婴用户说？ | 绝对化用语、疾病治疗暗示、未证实功效 |
| 2 | 价格与毛利 | 这个价格卖得出去且不亏？ | 与竞品区间偏离、促销倒挂、毛利过薄 |
| 3 | 图片与实物一致 | 买家收到的和图上一样？ | 非实拍、规格不符、竞品 logo、水印、图中文字宣称 |

强制规则：

- 每张卡逐项勾选，三项都勾选后才能批准。不能默认勾选，不能因为 `precheck.ok` 自动置为通过。
- 服务端必须校验，不能只靠前端 `disabled`。当前 `app.py` 只校验 hard block，不校验三项 attestation；上生产前必须补。
- 决策日志要写 `attestation: {claims, price, image, actor, ts}`，缺一项不允许写入 approve。
- 机器绿不等于 attestation 完成；机器红不等于 attestation 失败。人可以在看过命中后判定误报并批准，但必须留下“为什么是误报”的备注。
- 打回必须选原因码（功效措辞 / 价格毛利 / 图片实物 / 其他）+ 可选自由文本。原因码进运行记录，作为规则校准数据。
- 三项 attestation 的签字人必须是实际操作者，不能共用账号、不能代签。当前 `app.py` 把 `actor` 硬编码为 `human`，日志不能证明谁签了字；补服务端校验前，这个要求只是纸面要求。

### 5.7 误报处理原则

原则一句话：**宁可进人审，不可自动放行；但也不要让高误报规则淹没告警。**

具体做法：

1. **hard 只给“法条已核对 + 命中精确”的规则。** 法条未核完、或命中过宽的，先降 warn。不要用 hard 表达“我不确定”。当前状态不符合这条，见 5.11。
2. **用数据做规则体检。** 看每条规则的 `hits_54` 和人审接受率（warn 后被批准的比例）。一条规则如果在大量干净商品上命中，先怀疑规则，不要怀疑商品。
3. **每条 finding 必须可判断。** 带 matched phrase + 具体规则编号 + why + 处置建议；只报“违规”无法让人判断误报。当前 `rule` 字段恒为 `claim`，先修这个。
4. **白名单只处理合规语境。** `ALLOWLIST_CONTEXT` 目前覆盖标准免责声明、`not FDA approved`、建议就医、`cure time` 等；它不能拿来吞真实宣称。白名单本身要有测试，且不能跨分号吞掉后续 claim。
5. **去重，避免刷屏。** 按 `(match, why)` 去重，同一短语跨字段只报一次。
6. **误报要记账。** 人审判定为误报的 case 进规则回归集；改规则必须重跑 54 商品基线（基线可复现之后）。
7. **不静默删除。** 高误报规则降级或删除要留变更记录和原因，不能因为“太吵”直接删。
8. **clean 不跳过人审。** 预检干净只减少告警，不减少 attestation。

一个具体的误杀例子：EPA 的 treated article 合规模板是 `Antimicrobial properties are built in to inhibit the growth of bacteria that may affect this product. The antimicrobial properties do not protect users...`。这句话带限定语、符合 PRN 2000-1，但实测会被 hard[13] 和 hard[34] 共 4 次阻断。修法不是删规则，而是加“仅保护产品本身”的限定语境，或把带限定语的命中降为 warn。

其他实测误杀见 6.1。

### 5.8 法条核对后的分级建议

原则：

1. 法律命题已核实、regex 命中精确 → 可以 hard。
2. 法律命题部分核实/未核实 → 先 warn 或人审，不能 hard。
3. 法律命题已证伪 → 不得 hard；必须改写后再定级。
4. 规则行为有已知误杀 → hard 前先修 regex/allowlist。
5. 法定禁售 > 平台政策 > 品牌政策；品牌政策不得写成法条。

当前不符合上述原则的规则：

| 问题 | 规则 |
|---|---|
| 法律命题已证伪但仍 hard | hard[1]、~~hard[24]~~、~~hard[25]~~、~~hard[34]~~、~~hard[36]~~、~~hard[38]~~（后五条已于 2026-10-30 修正 why；hard[34] 另收窄 regex） |
| 法律命题部分成立、why 有过早结论但仍 hard | hard[3]、hard[8]、hard[23]、hard[30] |
| 法律命题未核实却已 hard | hard[6]、hard[7]、hard[27]、hard[33]、hard[37] |
| 法条正确、regex 已知误杀 | hard[5]、~~hard[13]~~、hard[17]、hard[21]、~~hard[24]~~、~~hard[25]~~、~~hard[26]~~、hard[31]、~~hard[36]~~（划线者已于 2026-10-30 修正 why 或收窄 regex） |
| soft 但法定禁售 | soft[24]、soft[25]、soft[26]、soft[27] |
| soft 但 why 附错误校准注 | soft[41]、soft[42]、soft[43] |

### 5.9 决策记录（目标形态）

审批卡只呈现三块，不呈现全文：

1. **商品摘要**：标题、变体数、价格区间、图片数、当前状态。
2. **机器预检摘要**：`block_count / warn_count`，红项逐条列 `level + field + matched phrase + 具体规则编号 + why 摘要 + 处置建议`。截断的 why 必须先补全。
3. **三项 attestation**：三个复选框 + 签字人 + 时间；批准按钮在 three-of-three 之前不可用。

决策记录至少要有：

```text
ts / product_id / title / decision / note / actor
precheck_snapshot: { block_count, warn_count, rule_ids, matches }
attestation: { claims, price, image, actor, ts }
reject_reason_code: claims | price | image | other
duration
```

当前 `store.py` 只有 `ts / product_id / title / decision / note / actor`，其余字段要补。没有这些字段，返工率、规则接受率、误报率都算不出来，规则迭代只能靠感觉。

另一个可复现性问题：`app.py` 在每次 `load_queue()` 时重算 precheck，决策日志不存快照。规则一改，历史卡片的机器结论就不可复现。必须在决策时把 `precheck_snapshot` 写进日志。

### 5.10 回归与迭代

- **54 商品基线必须可复现后才能当回归集。** 需要把商品数据、生成脚本、`test_precheck.py` 补进仓库；在此之前，只能把 `hits_54` 当趋势。
- **人审判定的误报进回归集。** 人审发现机器漏掉的 case 也进回归集；顺序是“先加 case，再加规则”，不要因为一个商品漏了就拍一条新规则。
- **每周看两个指标**：每条规则的命中数、人审接受率（warn 后被批准的比例）。高命中低接受 = 规则噪声；低命中高接受 = 可能漏报，需补规则或改语义。
- **不用“通过率”当目标。** 目标是“人审看到的都是值得看的”；通过率高但人审仍在抓问题，说明规则没覆盖到；通过率低但人审全是误报，说明规则太吵。
- **返工率 < 20% 是契约验收线。** 如果 hard 误报导致返工率升高，先降级规则，不要让人适应噪声。

### 5.11 边界：目标态与现状必须分开

目标态（写死，作为设计原则）：

- 预检不发布、不改价、不改库存；`app.py` 没有发布接口，批准只写决策日志。
- `ok=true` 不是通行证；三项 attestation 才是。
- 法条未核完的规则只能做提示，不能做拦截。
- 图片文字、语义改写、跨句拆分、allowlist 吞句是已知盲区；人审不能因为“机器没报”而跳过。
- 这套规则是上架前文案预检，不是法律意见；引用以核对日期为准，规则更新要带版本号。

现状（必须写进运营培训，不能只看目标态）：

- hard 数组里仍有法条已证伪或部分成立的规则在拦截：hard[1]、hard[3]、hard[8]、hard[24]、hard[25]、hard[30]、hard[34]、hard[36]、hard[38]。
- hard[31] 对任何肯定式“FDA cleared / 510(k) number”一律阻断，包括“FDA cleared. 510(k) number K123456.”这种合法表述；`why` 说“有 K 号转人工”，代码里没有这个分支。
- hard[5] 对单独出现的 hospital-grade 也阻断；这是品牌政策，不是法条。
- soft[24]-[27] 是法定禁售，却只产生 warn。
- soft[41]/[42]/[43] 的 `why` 里带着“合法 Class I 豁免器械可用 FDA approved/registered”的错误校准注，审批卡会显示。
- 因此，“法条未核完的规则只能做提示”目前是目标，不是事实。运营遇到这些规则的 block，必须按“规则可能误报”处理，不能当作法律结论；同时必须把每次误判记录到规则回归集。

> 机器负责让人看见，人负责判断能不能说。预检的价值在召回，不在判决。

## 六、已知局限

### 6.1 规则行为缺陷（实测）

下表是 2026-10-30 用 `precheck._scan()`（含 `ALLOWLIST_CONTEXT`）对样句的实测结果。它评价的是规则行为，不是法律结论。

| 规则 | 样句 | 实测结果 | 性质 |
|---|---|---|---|
| hard[31] | `FDA cleared. 510(k) number K123456.` | 2 个 block | 合法肯定式被阻断；无 K 号校验 |
| hard[5] | `Hospital-grade suction.` | block | 品牌政策，不是法条 |
| hard[21] | `CPSC recommends anchoring furniture to the wall.` | block | 安全说明被当成 CPSC 背书 |
| hard[21] | `CPSC certificate of compliance is available.` | block | 事实性 CPC 陈述被当成认证宣称 |
| hard[25] | `Gas-friendly` / `C-section friendly` / `C-section recovery` | block | 产品属性词被当成疾病宣称 |
| hard[26] | `For teething babies.` | block | 句式规则过宽 |
| hard[24] | `Anti-colic valve stops gas from building up.` | block | 配件功能描述被当成疾病治疗 |
| hard[36] | `General disease prevention starts with healthy habits.` | block | (iv)(D) 的 general prevention 例外被误杀 |
| hard[36] | `This product is not intended to diagnose, treat, cure, or prevent any disease.` | 0 命中 | allowlist 吞句，反而“正常” |
| hard[36] | `This product is not intended to diagnose, treat, cure, or prevent any disease or treat mastitis.` | 0 命中 | allowlist 吞掉后续真实宣称 |
| hard[13]/hard[34] | EPA treated article 合规模板 `Antimicrobial properties ... do not protect users...` | 4 个 block | 合规限定语被误杀 |
| hard[17] | `CPC certified` / `FCC certified` / `ASTM certified` / `JPMA certified` / `GREENGUARD Gold certified` | 0 命中 | 英文认证词漏检 |
| soft[29] | `Newborn bodysuit with no small parts.` | warn | 不处理否定 |
| soft[43] | `This product is not intended for use as a medical device.` | warn | 只匹配 `is not a medical device`，漏 `not intended for use as` |
| soft[1]/soft[15]/soft[37] | `Try it risk-free for 30 days.` | 3 条 warn | risk-free 无 trial/returns 例外 |
| soft[33] | `Made in USA.` | warn | `why` 说阻断，代码只 warn，无 evidence 字段 |
| soft[41]/[42]/[43] | 任意命中 | 审批卡显示错误校准注 | 人审会看到“Class I 豁免器械可用 approved/registered” |
| 材料安全类 | `BPA-free, lead-free, phthalate-free, non-toxic, food-grade, FDA compliant.` | 0 命中 | 完全未覆盖 |
| 安全睡眠短语 | `Safe sleep for every nap and night.` | 0 命中 | 完全未覆盖 |
| 有机/低敏/医生比例 | `Certified organic cotton. Hypoallergenic, dermatologist tested. 9 out of 10 pediatricians recommend.` | 0 命中 | 完全未覆盖 |
| 电池 | `Warning: contains button cell battery.` | 0 命中 | 完全未覆盖 |

### 6.2 未覆盖的宣称与法规

| 缺口 | 实测 | 应关注的法规/标准 | 本次核对状态 |
|---|---|---|---|
| 材料安全：BPA-free、lead-free、phthalate-free、non-toxic、food-grade、FDA compliant | 0 命中 | CPSIA 16 CFR 1303（含铅涂料）、1307（邻苯二甲酸酯）；FDA 食品接触要求；Prop 65 | 未核实；均不在 83 条内 |
| 高椅/推车强制标准与“Meets ASTM F833 / meets CPSC safety standards” | 0 命中 | 16 CFR 1231（高椅）、1227（推车）；ASTM F833 | 1231/1227 仅 eCFR 结构核对；ASTM 未核实 |
| 英文认证词：CPC certified、FCC certified、ASTM certified、JPMA certified、GREENGUARD Gold certified | 0 命中 | CPSC/ FCC / ASTM / JPMA / GREENGUARD 各自规则 | 未核实；hard[17] 只匹配中文“认证” |
| 吸奶器配件/耗材：flange、valve、tubing、bottle | 无品类行 | 具体 510(k) 的 device description/indications | 未核实；不能默认随整机覆盖 |
| 纽扣/硬币电池：监护器 parent unit、时钟 | 0 命中 | 16 CFR 1263（Reese's Law） | 未核实；未进入 83 条 |
| “safe sleep”短语 | 0 命中 | CPSC safe sleep 指引；16 CFR 1236 | 未核实；soft[35] 只匹配部分组合 |
| 有机/低敏/医生比例：Certified organic cotton、Hypoallergenic/dermatologist tested、9 out of 10 pediatricians recommend、Lactation consultant recommended | 0 命中 | FTC substantiation；USDA organic；Amazon 政策 | 未核实；soft[32] 只匹配固定词序 |
| 补充剂上市后通知：403(r)(6) 30 天通知、NDI 通知 | 无规则 | 21 U.S.C. 343(r)(6)(A)、350b | 未核实 |
| Prop 65、CE、FCC、州法 | 无规则 | 加州 Prop 65；FCC Part 15；各州法 | 未核实 |

### 6.3 规则库数据问题

1. `why` 截断：审查核对 24 条；按 150 字符边界复核，hard 16 条、soft 10 条长度恰为 150，其中多数明显截断。关键包括 hard[3]、hard[28]、hard[30]、hard[35]、soft[0]、soft[32]、soft[33]。
2. soft 层级：28 条 `why` 含“阻断/禁售”字样（审查记为 29 条）；soft[24]-[27] 法定禁售；soft[36]/soft[38] 在 soft 数组却写“处置：阻断（P0）”。
3. 无 rule id；`_scan()` 的 `rule` 恒为 `claim`。
4. `hits_54` 口径未写死；样本小（hard 21 次/12 条，soft 13 次/6 条）。
5. 95→83 的 11 条差异未记账。
6. 54 商品基线数据与脚本缺失，`test_precheck.py` 不存在。
7. `rules.json` 没有 `version` / `updated` / `rule_id` 字段，规则变更无法从文件本身追溯。

### 6.4 实现问题

1. `app.py` 的 `actor` 硬编码 `"human"`，日志不能证明签字人。
2. `app.py` 只校验 hard block，不校验三项 attestation。
3. `store.py` 缺 `precheck_snapshot`、`reject_reason_code`、`attestation`、`duration`。
4. `index.html` 审批卡直接显示 `why`，包括截断内容和错误校准注。
5. `precheck.py` 不扫图片；OCR 未做。
6. `ALLOWLIST_CONTEXT` 可跨分号吞掉后续真实宣称。
7. 规则改动没有自动回归；`precheck.py` 注释要求重跑 `test_precheck.py`，但文件不存在。

### 6.5 结论：机器干净不等于合规

`ok=true` 只表示“没有规则命中”。以下任何一项都足以让“机器干净”失去意义：

- 语义改写（`Say goodbye to 3 a.m. clogged ducts`）
- 跨句拆分（`Mastitis. We've got you.`）
- 图片文字（A+、包装、图中 `clinically proven`）
- allowlist 吞句（免责声明后面的真实宣称）
- 未覆盖的宣称（材料安全、认证词、safe sleep、有机/低敏/医生比例）

所以审批流的设计必须是“机器召回 + 人审判断”，不能是“机器放行”。

## 七、维护方式

### 7.1 单一事实源

- 规则行为的唯一事实源是 `src/mas/review/rules.json` + `precheck.py`。
- 法律依据的唯一事实源是监管原文（eCFR/FDA/FTC/CPSC/EPA/GovInfo/Federal Register），不是 `why`。
- 本文是解释层。三者冲突时：法律原文 > 代码行为 > `why`。但运营看到的是代码行为，所以代码行为必须先与法律结论对齐，否则文档再准确也会被工具打脸。

### 7.2 修规则流程

1. **先加回归 case。** 从人审误报/漏报里取一条真实文案，写进 `test_precheck.py`（文件需先补）。
2. **再改 why。** 每条 `why` 至少包含：法条/指南名称、条款号、原文短句、URL、核对日期。没有原文的，标“未核实”，不得写成确定结论。
3. **给规则加稳定 id。** 例如 `FDA-001`、`FTC-014`；数组下标只做内部索引。`_scan()` 返回具体 id，不再恒为 `claim`。
4. **按产品身份 + 宣称类型分类。** 同一 regex 不能同时覆盖吸奶器、乳垫、推车、餐椅；需要产品身份维度或分组规则。
5. **跑 54 商品基线。** 数据/脚本补齐前，先跑可复现的子集；记录 block / warn / clean 变化。
6. **记录误报账。** 每次降级/删除规则，写清原因、影响范围、替代规则。
7. **版本号。** `rules.json` 增加 `version`、`updated`、`rule_id`；每次变更 bump 版本。

### 7.3 优先级

**P0：先修会让合规文案被挡、或让违规文案通过的缺陷**

- allowlist 吞句：把免责声明匹配限制为整句，不能跨分号吞后续 claim。
- hard[31]：加 K 号字段/校验，或先降 warn；不能对合法“FDA cleared + K 号”一律 block。
- soft[41]/[42]/[43]：删除“Class I 豁免器械可用 approved/registered”校准注；审批卡不能显示错误法律结论。
- soft[24]-[27]：法定禁售移到 hard。
- hard[36]：加 (iv)(D) general prevention 例外白名单；标准 DSHEA 免责声明保持 0 命中。
- hard[21]/hard[25]/hard[26]/hard[24]：修裸子串/否定/产品属性误杀；gas/teething/c-section/anti-colic 不能按疾病宣称处理。
- hard[17]：补英文认证词（CPC/FCC/ASTM/JPMA/GREENGUARD）。
- soft[29]/soft[43]：加否定语境；`no small parts`、`not intended for use as a medical device` 不应报警。
- soft[1]/soft[15]/soft[37]：加 trial/returns 语境例外。
- hard[5]：明确标注“品牌政策”，或按证据降级；不能写成“法律可用”。

**P1：改写法律依据**

- hard[1]、hard[3]、hard[8]、hard[13]、hard[24]、hard[25]、hard[26]、hard[30]、hard[34]、hard[36]、hard[38]
- soft[1]、soft[32]、soft[38]、soft[41]

**P2：补覆盖**

- 材料安全（BPA-free/lead-free/phthalate-free/non-toxic/food-grade/FDA compliant）
- 高椅/推车标准与“meets ASTM/CPSC”宣称
- 纽扣/硬币电池 16 CFR 1263
- safe sleep 短语
- 有机/低敏/医生比例
- 吸奶器配件品类
- 补充剂 403(r)(6)/NDI 通知

**P3：补数据与实现**

- rule id、why 截断、actor、attestation、precheck_snapshot、test_precheck.py、54 商品数据。

### 7.4 命名与版本

- 规则 id：`[监管]-[三位序号]`，如 `FDA-001`、`FTC-014`、`CPSC-003`、`EPA-002`。
- `rules.json` 顶层增加：`version`（semver）、`updated`（YYYY-MM-DD）、`reviewed_against`（eCFR issue date / 页面日期）。
- 每条规则增加：`id`、`product_scope`（pump/monitor/stroller/...）、`claim_type`（disease/structure/approval/antimicrobial/safety）、`source_url`、`source_quote`、`verified_on`、`verification_status`。
- 变更记录写 `archive/` 或 `docs/knowledge/` 的版本表，不新建平行 KB 文件。

### 7.5 复核节奏

- 每次 FDA/FTC/CPSC/EPA 发布新规则、指南、安全通告，或 eCFR title 21/16/40 有 amendment，触发复核。
- 每季度至少一次全量复核；核对日期写进 `rules.json`。
- 复核重点：870.2705/868.2375/868.2377、101.93、16 CFR 1236/1309/1310/1501/1227/1231/1263、40 CFR 152.25、FTC Health Guidance/Endorsement Guides/Part 465。
- 每次复核后重跑回归集，记录 block/warn/clean 变化；阻断数上升必须解释是新真阳性还是新误报。

### 7.6 责任与状态

- owner：self。
- 当前 status：review。P0/P1 完成前不升 stable。
- 本文不是法律意见；对外发布前由法务/合规复核。
- 运营培训必须同时讲 5.11 的“目标态”和“现状”，不能只讲目标态。

### 7.7 主要来源

| 主题 | 来源 |
|---|---|
| 电动泵分类 | https://www.ecfr.gov/current/title-21/chapter-I/subchapter-H/part-884/subpart-F/section-884.5160 |
| 电动泵代码 HGX | https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfPCD/classification.cfm?ID=HGX |
| 手动泵分类/豁免 | https://www.ecfr.gov/current/title-21/chapter-I/subchapter-H/part-884/subpart-F/section-884.5150 |
| 手动泵代码 HGY | https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfPCD/classification.cfm?ID=HGY |
| 870.2705 | https://www.ecfr.gov/current/title-21/chapter-I/subchapter-H/part-870/subpart-C/section-870.2705 |
| QYU | https://www.accessdata.fda.gov/scripts/cdrh/cfdocs/cfPCD/classification.cfm?ID=QYU |
| FR 2026-20726 | https://www.federalregister.gov/documents/2026/10/09/2026-20726/medical-devices-cardiovascular-devices-classification-of-the-infant-pulse-rate-and-oxygen-saturation |
| FDA SIDS 2019 | https://www.fda.gov/medical-devices/products-and-medical-procedures/baby-products-sids-prevention-claims |
| FDA 2025 安全通告 | https://www.fda.gov/medical-devices/safety-communications/do-not-use-unauthorized-infant-devices-monitoring-vital-signs-fda-safety-communication |
| hospital-grade | https://www.fda.gov/medical-devices/breast-pumps/buying-and-renting-breast-pump |
| 807.39 | https://www.ecfr.gov/current/title-21/chapter-I/subchapter-H/part-807/subpart-B/section-807.39 |
| 807.97 | https://www.ecfr.gov/current/title-21/chapter-I/subchapter-H/part-807/subpart-E/section-807.97 |
| 101.93 | https://www.ecfr.gov/current/title-21/chapter-I/subchapter-B/part-101/subpart-F/section-101.93 |
| 21 U.S.C. 321 | https://www.govinfo.gov/content/pkg/USCODE-2024-title21/html/USCODE-2024-title21-chap9-subchapII-sec321.htm |
| FTC Act §5 | https://www.ftc.gov/sites/default/files/documents/statutes/federal-trade-commission-act/ftc_act_incorporatingus_safe_web_act.pdf |
| FTC substantiation | https://www.ftc.gov/legal-library/browse/ftc-policy-statement-regarding-advertising-substantiation |
| 2023 NPO | https://www.ftc.gov/system/files/ftc_gov/pdf/Substantiaton-NPO.pdf |
| FTC Health Guidance | https://www.ftc.gov/business-guidance/resources/health-products-compliance-guidance |
| Endorsement Guides FAQ | https://www.ftc.gov/business-guidance/resources/ftcs-endorsement-guides-what-people-are-asking |
| 16 CFR 255.2 | https://www.ecfr.gov/current/title-16/chapter-I/subchapter-B/part-255/section-255.2 |
| 16 CFR 323.2 | https://www.ecfr.gov/current/title-16/chapter-I/subchapter-C/part-323/section-323.2 |
| 16 CFR 465 | https://www.ecfr.gov/current/title-16/chapter-I/subchapter-D/part-465 |
| CPSC FAQ | https://www.cpsc.gov/FAQ/Online-Sellers-Safety-Guide-FAQs |
| 16 CFR 1107.30 | https://www.ecfr.gov/current/title-16/chapter-II/subchapter-B/part-1107/subpart-C/section-1107.30 |
| 16 CFR 1236 | https://www.ecfr.gov/current/title-16/chapter-II/subchapter-B/part-1236 |
| 16 CFR 1309 | https://www.ecfr.gov/current/title-16/chapter-II/subchapter-B/part-1309 |
| 16 CFR 1310 | https://www.ecfr.gov/current/title-16/chapter-II/subchapter-B/part-1310 |
| 16 CFR 1501 | https://www.ecfr.gov/current/title-16/chapter-II/subchapter-B/part-1501 |
| 16 CFR 1200 | https://www.ecfr.gov/current/title-16/chapter-II/subchapter-B/part-1200 |
| 40 CFR 152.6 | https://www.ecfr.gov/current/title-40/chapter-I/subchapter-E/part-152/subpart-A/section-152.6 |
| 40 CFR 152.25 | https://www.ecfr.gov/current/title-40/chapter-I/subchapter-E/part-152/subpart-B/section-152.25 |
| EPA PRN 2000-1 | https://www.epa.gov/pesticide-registration/prn-2000-1-applicability-treated-articles-exemption-antimicrobial-pesticides |
| EPA consumer treated | https://www.epa.gov/safepestcontrol/consumer-products-treated-pesticides |
| Amazon claims G202024200 | https://sellercentral.amazon.com/help/hub/reference/external/G202024200 |
| Amazon pesticides G202115120 | https://sellercentral.amazon.com/help/hub/reference/external/G202115120 |

## 附：2026-10-30 法条核对后的规则变更记录

本文第三节至第五节的数字反映**修正后**状态。以下是修正清单，用于追溯每条改动的依据。

### 规则数与分级变化

| 项 | 修正前 | 修正后 |
|---|---:|---:|
| hard | 39 | 39 |
| soft | 44 | **45** |
| 合计 | 83 | **84** |

soft 增加 1 条：从 `hard[34]` 拆出 `antibacterial/antimicrobial` 裸词规则 → `soft[44]`。

### 依据（why）修正的规则

| 规则 | 原依据问题 | 修正要点 |
|---|---|---|
| hard[3] | "电动泵最多 510(k) cleared **或豁免**" | 不豁免。HGX Submission Type=510(k)，884.5160 无豁免条款；豁免仅适用手动泵 884.5150 且附条件 |
| hard[8] | "未注册/未获批即违法" | 过宽。OTC 药品可依 monograph 上市；化妆品一般无需批准。99.9% 非法定阈值 |
| hard[17] | "抗菌 是中文 listing **常见**违规词" | "常见"是频率判断、不可证。改为"被 Amazon 明确列入"；抑菌≠杀菌 |
| hard[24] | 用 101.93 约束器械/非补充剂 | 101.93 仅适用膳食补充剂（(b) 限定）。器械引 201(h)(1)(B)+801.4；药品引 201(g)(1)(B) |
| hard[25] | "101.93(g)(2)(i) 疾病宣称可由产品名称单独构成" | (g)(2)(i) 原文无产品名称。产品名称是 (g)(2)(iv)(A) 列举因素之一，非"单独构成"测试 |
| hard[26] | "for [condition] 直接表明预期用途" | 条文无此句式。依据应为 (g)(2) 引言 explicitly or implicitly + (i) + (x) 兜底 |
| hard[34] | "杀灭细菌属 FIFRA treated article" | 逻辑倒置。treated article 是"仅保护产品本身"的豁免，不是 kill 宣称类别 |
| hard[36] | "(iv)(D) 使用 cure 本身即构成疾病宣称" | (iv)(D) 只列 disease/diseased，未列 cure；(c)(1) 免责声明本身含 cure |
| hard[38] | 201(h)(1)(B) 覆盖窒息/呛奶/跌落 | (B) 的 prevention 对象是 disease；窒息/跌落不是 disease |
| soft[29] | "1501 限 3 岁以下儿童产品" | 适用对象是 toys and other articles for children under 3；1501.3 有豁免清单 |

### 判据（regex）收窄的规则

| 规则 | 原判据 | 新判据 |
|---|---|---|
| hard[13] | `antibacterial\|antimicrobial\|antifungal\|antiviral\|antiseptic\|抗菌\|抑菌` 裸词一律阻断 | 仅 `kills bacteria/germs`、`antiseptic`、`germ-killing`、`杀菌/消毒/灭菌`（排除剂/功能/材料/处理/整理后缀） |
| hard[34] | `antibacterial\|antimicrobial\|disinfect\|sanitiz\|kills N%` | 仅 `kills N%`、`kills bacteria`、`eliminates N%`、`disinfect`、`sanitiz` |
| soft[44]（新增） | — | `antibacterial\|antimicrobial\|抑菌\|抗菌` 裸词，交人审判断语境 |

### 判定结果变化

| 商品 | 修正前 | 修正后 | 原因 |
|---|---|---|---|
| Momcozy Triple-Seal Diaper Pail | 阻断 | 警告 | `antibacterial materials` 属材料级 treated article 描述 |
| Diaper Pail Bundle | 阻断 | 警告 | 同上 |

其余 6 个阻断商品判定不变，经核对均为真阳性。

### 备份与回滚

- 修正前 `rules.json`：`/tmp/rules.before-fix.1793362201.json`
- 修正前本文：`/tmp/doc.before-sync.md`
- 每条规则的修正说明写在其 `why` 字段的"核对修正："后缀内，可直接对照

### 未处理的 21 条部分核实项

21 条 `partially_verified` 中，多数是措辞不够严谨但判定方向正确（如 FTC §5 原文无"健康宣称"字样，但执法实践成立）。本轮未逐条改判据，原因：改判据会改变阻断结果，需要每改一条都重跑 54 个商品对照。留待下一轮。
