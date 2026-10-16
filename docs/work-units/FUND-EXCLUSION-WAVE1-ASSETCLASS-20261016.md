# 确定性资产类别排除 Wave 1（2026-10-16）

RESULT = FUND_EXCLUSION_WAVE1_ASSETCLASS_COMPLETE

本包仅为候选研究证据层 `WAVE1_HARD_NON_TARGET`。从固定的 13,822 个 `CHANNEL_UNKNOWN` 精确代码出发，确定排除 3,993 只，剩余 9,829 只；模糊项 254 只全部保留。上游 Funnel/机械子集的独立接受状态不因本轮升级；不改变生产、原法律分类、channel_class、index_class 或目标总数。

| 集合 | 唯一代码数 |
| --- | ---: |
| PROVEN_MONEY_MARKET | 294 |
| PROVEN_BOND | 3641 |
| PROVEN_REIT | 44 |
| PROVEN_GOLD | 14 |
| RAW_CATEGORY_SUM | 3993 |
| OVERLAP_CODE_COUNT | 0 |
| UNIQUE_HARD_NON_TARGET_UNION | 3993 |
| AMBIGUOUS_ASSET_CLASS | 254 |
| WAVE1_REMAINING | 9829 |

四类先分别形成精确代码集合，再求唯一并集。实际 overlap 清单：[]。本次没有 overlap，不能把此事实推广到后续批次。

## 来源与可复核性

- source main：`a949d88ca81d8994a033aa795a80c85876ac7181`；实际 fetch 后 origin/main 与预期一致。
- Funnel：`803a4502ae47e21f1d50685530a3a1e30e4520d4`；实际 parent `a949d88ca81d8994a033aa795a80c85876ac7181`。
- 机械子集：`39918b3148e75f93250e9fb94743cbf7d12ee05a`；实际 parent `a949d88ca81d8994a033aa795a80c85876ac7181`。它与 Funnel 是同 parent 的候选分支，并非 Funnel 的后继提交；子集三份文件记录其来源 Funnel，且本脚本直接从两个 Git blob 重验唯一抽取条件及全部继承字段，解释了这条 lineage。
- 子集输入：`docs/work-units/FUND-CHANNEL-UNKNOWN-13822-20261016.csv`，固定 39918b3148e75f93250e9fb94743cbf7d12ee05a；不从 Worker 摘要重建集合。
- 官方快照：CSRC《公募基金产品索引（截至20260630）》原始本地 XLSX，SHA256 `0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0`。以标准库读取原始 XML，逐码核对全部 14,170 条代码与官方简称；排除证据含原始 Sheet1 单元格位置。
- 其他输入的 commit、Git blob、SHA256、字节数，以及既有本地法律文本的 hash 绑定，见 JSON `source_input_bindings` / `retained_local_official_evidence_bindings`。

## 判定口径

精确关联 `primary_code`；不按 fundId、同名、模糊名称或跨代码份额传播身份。`-names.csv` 保存 13,822 码全部已观察官方名称及每个名称的来源字段定位；当前目录、registry、交易所名称用于冲突发现与佐证，单独出现的后期类型不回填 cutoff 法律类型。

可采证据是自有 cutoff 法律名称、明确自指的法律产品字段/黄金价格跟踪 mandate，或官方 cutoff 产品简称中明确表达产品类别的强名称。债券正式类别词和明确子类（纯债、短债、可转债、信用债、国债、政金债、定开债等）作为产品名称证据；不扫描全文中比较基准、风险比较、股票基金的债券投资策略来排除。EID `classificationCode` 全为空，`fundSign` 未解码为资产类型。

名称或正式类型冲突一律保留；`340001 兴全可转债混合` 保留。债券 FOF 暂不能等同普通法律债券型，亦保留。黄金股/黄金产业股票 ETF 及联接不等同黄金商品基金；12 只相关主题代码保留，`518890 中银黄金` 仅有短名亦保留。`508015` 的官方全名明确“封闭式基础设施证券投资基金”，虽 snapshot 无 REIT 字面，仍有正面证据。`180801` 只有后期目录名出现 REIT 而 cutoff 名为“首钢绿能”，保守保留。

模糊原因计数（允许一代码多原因）：`{"AMBIGUOUS_BOND_STYLE_NOT_LEGAL_BOND_TYPE":4,"ASSET_CLASS_CONFLICT":31,"ASSET_CLASS_TIMING_OR_FORMAL_EVIDENCE_INSUFFICIENT":90,"GOLD_NAME_INSUFFICIENT":1,"GOLD_THEME_OR_PRECIOUS_METALS_NOT_PROVEN_GOLD_PRODUCT":12,"NAME_HINT_WITHOUT_FORMAL_ASSET_CLASS":130}`。未命中强证不代表目标或非目标；剩余仅等于原集合减去有证并集，没有附加过滤。

## 安全控制与完整性

同一判定器用于已知 10 只 S&P 500 / 29 只 Nasdaq-100；39 只硬排误报为 0，回归 PASS。159 只既有 NON_TARGET_PROVEN 正控制命中 2 只，具体代码 `["160719","320013"]`，由其自有法律字段证明黄金价格跟踪，而非因既有 non-target 标签命中；其余控制不要求全部归入本轮四类。全部 198 条控制及证据见 `-controls.csv`。

已离线验证原始官方快照和各输入 hash；保存后重新读取 CSV，排除与剩余均逐码唯一，交集 0，并集严格等于来源 13,822，无丢码、无额外代码，所有剩余继承字段逐字符串不变，顺序严格为原集合减去并集。分类器还执行黄金股、偏债混合、固收+、风险比较、债券策略、跨来源类型冲突、后期目录和缺失证据等对抗性检查。

`NEW_EXTERNAL_REQUESTS = 0` 表示本轮未新增外部基金数据 HTTP 请求；用户明确要求的 `git fetch origin` 已执行，作为仓库 lineage 核验另行记账。未请求基金公司官网、法律正文或其他网站。

## 交付与重跑

交付同前缀的 `-excluded.csv`、`-remaining.csv`、`-ambiguous.csv`、`-names.csv`、`-controls.csv`、`.json`、本报告、`-classifier.py` 和 `.sha256`。CSV 使用 UTF-8 BOM / LF，代码为六位文本。SHA256 manifest 覆盖其余全部交付文件；manifest 自身最终 SHA256 在返回包单列，避免自哈希循环。

重跑：`python docs/work-units/FUND-EXCLUSION-WAVE1-ASSETCLASS-20261016-classifier.py`；只检查不写文件：追加 `--inspect`。需要来源 Git 对象及 JSON 已绑定的既有本地官方材料，不联网、不安装依赖。所有原始输入均读固定 Git blob，不消费可变工作副本。

本分支从指定 main 建立，只提交本前缀新增研究 artifact；不 push、不 merge。下一步 `RETURN_TO_OWNER_FOR_WAVE2`，到此停止。
