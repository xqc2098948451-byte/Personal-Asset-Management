# SOURCE02 官方 QDII 分类来源核查（2026-10-15）

作者证据候选，独立精确 SHA 审查待进行。`SOURCE-02 = NOT_PASS`。当前没有取得适用于固定快照且带完整覆盖语义的官方基金级 QDII 代码全集，因此未完成官方 QDII 交集或最终目标筛选。

权威起点：`31a50569c70233d7d88fd3fdc775677ae5c768e0`，分支 `source02-qdii-official-next-20261015`。治理为 `MANUAL_GIT_GOVERNANCE`；`.gpt-codex/**` 保持历史归档。本次仅新增本组三个文档/数据文件，未修改已受审文件、frozen、DEVELOPMENT_STATUS 或 runtime。

## 固定快照与日期

复用已取得的[证监会官方 XLSX](https://www.csrc.gov.cn/csrc/c101900/c1029655/1029655/files/公募基金产品索引（截至20260630）.xlsx)，原件路径及完整 hash 见同名 JSON `fixed_snapshot.raw`。重新从实际 XLSX 单元格解码，`Sheet1!A1:D14172`，第 2 行字段为序号、基金代码、基金简称、设立日期，第 3–14172 行实际 14,170 条主代码、14,170 个唯一代码。原件 1,062,379 bytes，SHA256 `0f6ac234b792bb6334c0c94ec37fa6c0548363c80017c946d11a5c7e95d3a9e0`。没有基金分类、完整法律名称、标的指数或联接关系字段。

分开保存 snapshot cutoff `2026-06-30`、official issue field `2026-07-19`、网页 PubDate/generated `2026-08-22 19:47:19`。本次单次正常 TLS GET 取得[官方索引网页](https://www.csrc.gov.cn/csrc/c101900/c1029655/content.shtml)原始 HTML，SHA256 `b8aabe0a1545f229851f23e6ebe230db3ae8b588d9e0fe75a6eab5133824f590`，11,973 bytes。issue 来自网页 description 的独立日期字段，PubDate/generated 来自相应 meta；不合并，不推断时区。

## 已检查的官方来源及边界

1. CSRC 官方域名下对 QDII 基金名录、列表、产品代码分类、相关名录进行有界搜索。取得固定索引和监管公开入口，但本轮没有取得能将固定快照逐码划分 QDII / 非 QDII 的分类表。搜索未取得不证明该表不存在。机构资格、境外投资额度、旧年报中的汇总数量均未作为基金全集。
2. 从[中基协统计索引](https://www.amac.org.cn/sjtj/tjbg/gmjj/index_1.html)公开链接取得[《公募基金市场数据（2026年6月）》](https://www.amac.org.cn/sjtj/tjbg/gmjj/202607/P020260723642575271747.pdf)完整 PDF，单页，84,212 bytes，SHA256 `75c35897686f44ab88d855e08bf68de1976a6235b18f64ef78bf9a5bd4721056`。作者渲染并目视核对全页：截至 2026/6/30，QDII 342 只、全部基金 14,353 只；脚注说明不包括向证监会报送清盘的基金，数据来源为证监会。它没有基金代码，且总量与固定 XLSX 不同。342 是该统计口径下的汇总数，不能证明 342 个成员全部存在于固定快照，不能直接设为交集数，也不能用 `14170 - 342` 生成非 QDII 排除数。两个总体的具体差异未取得权威解释。
3. [中基协产品查询目录](https://www.amac.org.cn/fwdt/wyc/jgcprycx/cpcx/)完整公开 HTML，326,909 bytes，SHA256 `ac938e85d9e5e09d418912c3994a8bc15dc7eb302f4e60c4433cfbd2d1ab2e17`。已暴露目录含私募/资管产品及公募基金业绩比较基准要素库。未把私募备案列表当公募 QDII 名单。
4. 对该目录公开暴露的[公募基金业绩比较基准要素库](https://www.amac.org.cn/fwdt/wyc/jgcprycx/cpcx/gmjjyjbjjzyskcx/)作一次本地正常 TLS GET，350,968 bytes，SHA256 `e945a48c4b4bc2f4416f716b41d996b6904e08582b7229fcacd25b7a98100e26`。取得一类库/二类库与动态空表模板，正文注释为“上述指数名称源自对应指数公司中文官方网站”。HTML 注释中的示例 QDII 表头不是实际分类行。没有取得基金级历史分类数据，没有执行脚本或猜测内部 API。

CSRC EID 门户由协调主任务另行有界检查，本 lane 未重复访问。若 EID 能公开给出基金类型列表，仍需证明分页完整性、历史适用期、终止基金覆盖，以及主代码/份额代码的连接语义，才能接入第一阶段分类。

## 确定性最小映射

同名 CSV 对原始快照全部 14,170 个主代码各输出一行，严格保留六位代码；简称保留在明确标为 `NOT_CLASSIFICATION` 的来源列。没有逐个检索 14,170 份法律文件，也未泛搜旧 264 条。

本 lane 没有作新的行级 QDII 事实确认。14,170 行为 `QDII_CLASSIFICATION_UNRESOLVED`，处置为保留待分类、不得排除。`OFFICIAL_QDII_CONFIRMED` 和 `OFFICIAL_NON_QDII_CONFIRMED` 的新断言数均为 0；这两个 0 只计本 lane 的已作断言，不能解释为实际 QDII 或非 QDII 集合为空。完整官方 QDII 数、精确交集数、完整已证非 QDII 数保持 `UNKNOWN`。

独立 target 列使用 `UNRESOLVED_TARGET_RELATION`，同时强制标明 `NOT_EXECUTED_QDII_GATE_UNESTABLISHED`。这些是本次尚未执行目标阶段的占位状态，不是撤销以前确认的 38 个目标关系候选或 5 个已证明无关的行。旧 307 行 discovery 逐码状态及证据引用保留在单独 `NOT_REASSESSED` 列，未直接用于官方 QDII 分类；另外 13,863 行只是没有旧 discovery 引用，不是非目标或非 QDII 排除。原 13/13 联接关系、40/40 管理人闭环不重证、不改写。

最终 S&P500、Nasdaq100、总目标基金数及必需 OTC 份额数全部 `UNKNOWN`。342 的汇总数不能弥补成员级缺口。不得根据简称、完整名称字符串、benchmark 中出现指数名、或混合 benchmark 权重自行建立最终集合。

## 最小后续输入与停止边界

需要能覆盖截至 2026-06-30 的官方基金级 QDII 代码名单或明确分类导出及完整性语义，再对固定 XLSX 做 exact code 交集。随后才在官方 QDII 子集上复用或补充法律跟踪目标/ETF 联接证据，并处理必需 OTC 份额。当前停止扩展无结果的分类检索路径，保留 EID 独立入口待主任务反馈；不对全部公募基金或旧 discovery 集合进行盲目逐份说明书下载。

证据目录为 `D:\Asset Manage\next-wave-evidence-20261015\source02-qdii`。只含公开来源原件、派生文本/渲染、抓取回执和本轮工具文本。`*-WEB_TEXT_ONLY.json` 是工具输出归档，不是官方响应原始字节，不能用其 hash 冒充 PDF hash。初期搜索输出没有全部持久化，因此调用数量仅为作者声明（9 次 web 工具调用、16 个 search query、4 次本地公开 HTTP GET），不称完整工具审计。网络抓取采用默认 TLS 校验、禁用代理、不跟重定向、无认证，每个本地 URL 一次；未接触私有 quote/quarantine。

## 复现与验证

外部 `build_mapping.py` 路径及 SHA256 见 JSON `outputs.generator`。它校验复用原件 hash，以 ZIP/XML 标准库读取 XLSX sharedStrings 和 Sheet1，对第 3 行起 B 列数字代码补足六位，核对 14,170 条/唯一数，按旧 CSV 精确主代码左连接引用，再写 UTF-8 无 BOM、LF 的固定列 CSV。没有对基金名称运行分类条件。

已运行输入/输出计数、唯一代码集合、输入原件及公开原件 hash、57 个 frozen blob 校验；mismatch 0。提交前另跑 `git diff --check`、JSON/CSV 重读及文件范围核对。backend tree 保持 `ccccfc77c8c7a7dc78e59707830e12bdd15d677d`。docs/evidence-only，未运行 full backend，未继承旧 full PASS 作为本次成果。

本文件不授予 SOURCE02 PASS、WU-014/WU-016、recurring-use、scheduler/cleanup、Gate8/Gate9、Release/Deployment 或服务器部署权限。
