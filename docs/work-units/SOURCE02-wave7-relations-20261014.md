# SOURCE-02 wave7 离线目标关系组合证明

Authoring base/main `6b88f1ff3bbb6604c34fddec688e9db114ee7fe1`，`MANUAL_GIT_GOVERNANCE`，Product/Frontend V3、Architecture V10、Plan V7。本轮是 evidence author，不是独立 reviewer。**仅在 wave6 的 13 条反向候选边中新增关闭 8 条关系；SOURCE-02 仍 NOT_PASS，实际目标基金及完整所需份额总数仍 UNKNOWN。** 网络请求 0、raw capture 0，既有原件不改。

关系字段允许组合多份官方原件：feeder 的明确目标定义，parent ETF 的精确法定身份/代码或明示别名链，以及固定 CSRC 主码身份一致时，可证明同一关系；不要求一份文件同时出现所有代码。管理人字段独立核验，未证明的管理人不因品牌、网站 footer 或同名推断。原始 bytes、完整 SHA256、页/段/行定位及组合规则见[机器证据](SOURCE02-wave7-relations-evidence-20261014.json)。

## 本轮关系变更

| Feeder 主码 | 目标 ETF 代码 | 有效组合证明 |
| --- | --- | --- |
| 000834 | 159513 | 大成招募书 `454e82…` physical p7 明确目标法定名；ETF 更名公告 `77f403…` p1 把该法定名绑定 159513，并明确变更场内简称、法定名/代码不变 |
| 015299 | 513300 | 华夏招募书 `ca12bb…` p6 明确目标法定名；parent 季报 `04b490…` p1/p3 精确名称、513300、管理人 |
| 016055 | 513390 | 博时 DOCX `f514d7…` body paragraph 157 明确目标法定名；官方招募书披露页 `6c5be7…` HTML166–183 的法定标题和 fundCode=513390 breadcrumb；另有 `608c80…` HTML222 明确 ETF 短名/513390 |
| 040046 | 159632 | 华安招募书 `320c43…` p10 明确目标法定名；parent 产品页 `6254e2…` HTML582–589 明确法定名/159632；同招募书 p39 的命名目标基金表补证 parent 管理人 |
| 050025 | 513500 | 博时 DOCX `cb2d52…` body paragraph 109 明确目标法定名及“博时标普500ETF”别名；官方产品文章 `608c80…` HTML217 明确该别名/513500，同时明列 feeder A050025/C006075 |
| 161130 | 159696 | 易方达 feeder 产品页 `10a939…` 明确“通过投资于易方达纳斯达克100ETF”及精确 feeder 身份；parent 页 `b56313…` HTML1897–1942 把该 ETF 通用简称、法定名和159696绑定；parent 展示简称附 QDII 类型后缀，无身份冲突 |
| 018064 | 159655 | 华夏开放业务公告 `a8e8bc…` p11 明确目标法定名及联接性质；parent 季报 `377f1a…` p1/p3 精确法定名、159655、管理人 |
| 018966 | 159660 | 汇添富招募书 `3bc64a…` p11 明确目标法定名与简称；parent 页 `48ae67…` HTML3100–3156 精确法定名、159660、管理人 |

八条关系均与固定《公募基金产品索引（截至20260630）》中的 feeder/parent 主码行回连。法定名只进行空白与等价括号规范化；不删改具有身份意义的词。博时 050025 使用原件明示的法律别名链；016055 使用官方披露页的具体基金 code context，不把请求 URL 的意图单独充当内容身份。易方达使用官方产品说明明确指定的通用目标别名与 parent 身份表组合，不以季度持仓推 feeder。

博时两个 DOCX 的“期末投资目标基金明细”分别在 all-paragraphs 574–588 与426–440，明确命名目标 ETF 及管理人；华安招募书 p39 也有同类命名目标表。这些表仅补充 parent 管理人/已定义目标的别名。feeder 关系先由目标法律定义或明确官方联接投资说明独立成立，不从普通 FOF 持仓或基金经理兼任推断。

最终此 **13-edge 既有候选集合**：8 条本轮组合关闭 + 2 条继承的明确代码关系（270042→159941、019547→159659）=10 条已证明关系；3 条未决。这个数量不是完整 target universe，也不证明完整反向 feeder 集合。[关系表](SOURCE02-wave7-relations-reverse-20261014.csv)同时保留候选代码与已证明目标代码，未决行的 exact_target_code 仍 UNKNOWN。

## 仍缺的关系

| Feeder 主码 | 精确缺口 |
| --- | --- |
| 016532 | 既有 v10 / wave6 exact 仍缺明确 legal benchmark/target 定义。parent159501 产品列表原件已把159501与“嘉实纳斯达克100ETF（QDII）”绑定；该行尚未证明完整法定名或精确 per-product manager，列表身份事实不能单独关闭 feeder 关系 |
| 017028 | benchmark 与 ETF_FEEDER 类型继承成立，但明确目标法定名/代码定义仍缺。parent159612 的精确身份/管理人本轮补证，单独不能证明它就是该 feeder 的目标 |
| 019524 | 固定快照身份和已证明 manager 保留，精确 feeder 目标定义、所需份额向量仍缺；本离线 lane 不伪造513110绑定 |

不把这些缺口转换成排除，不重试已失败 DNS/TLS/WAF，不扩到开放世界或全部14,170法律文档。

## 管理人字段补证

从已受审原始 PDF/HTML/DOCX 明确补出 12 个此前 UNKNOWN 主码：`096001、159612、159632、159655、159660、159941、513300、513500、513650、513390、159513、159696`。25 个原有管理人字段保留，因此40主码中37已知、3仍 UNKNOWN；不同精确 manager 名称仍18，不能把主码数当管理人机构数。[管理人表](SOURCE02-wave7-relations-managers-20261014.csv)逐行记录新旧来源与精确缺口。

`513100` 的既有产品页只足以绑定简称/code，未取得精确 per-product manager 声明；`159501` 的旧列表有同一产品行的 short-name/code 明确绑定，但该行未证明完整法定名或精确 per-product manager；`159659` 的既有产品 identity block 有法定名/code，但未选出精确 per-product manager 字段。三者保留 UNKNOWN，泛化公司介绍/品牌/footer 不替代该字段。已知关系与未决 manager 字段分开，后者不将已经成立的关系降回未知。

## 验证与边界

作者离线检查应 fresh 核对24个引用原件的原始 hash、法定名/别名/code/manager 的精确定位、8新增/2继承/3未决计数、12个 manager delta、fixed snapshot 两端行码及 Git 输入 blob。307候选队列、82已评估份额、classification/currency/class 向量和既有波次不改；本轮时间仅是离线分析截止，不是 current official refresh。

只新增 `docs/work-units/SOURCE02-wave7-relations-*`。外部作者脚本/derived 在 `D:/Asset Manage/continuation-evidence/source02-wave7-relations-20261014`。Frozen、runtime、`.gpt-codex`、accepted manifest、scheduler、cleanup 不改，docs-only 不跑 full backend。条款/周期准入仍独立 `NOT_ADMITTED_NOT_IMPLEMENTED`；未取得 source license，不宣布 SOURCE PASS 或实施 WU014/016。ordinary author commit 后由根代理安排 fresh exact-SHA 独立 review；本轮不 merge/push。

## 作者证据准确性更正 V2

独立审查发现原 Work `fd476cb0807aefc808de7486d29613da43f88550` 的“没有159501”陈述错误。本轮复核不变原件 SHA256 `78edf25c3d67804939dca7b530341c4496875a91f5c596c445ea0d2f4e0a470b`、676,348 bytes：两处 code offset 为582237/582693，LF物理行12251/12260，同一 `<tr>` 的产品和历史链接把159501与“嘉实纳斯达克100ETF（QDII）”绑定。code 位于 href 属性；旧派生先剥离 HTML 标签，丢失属性后将 text-only 未命中误作 raw absence。新 V2 派生保留原始属性、字节定位与 fragment hash。旧提交、旧 lossy derivative、旧作者收据完整保留，新验证收据/hash 单独绑定；当前 JSON/CSV 的错误 remaining 文案与 parent 列表身份引用同步更正。manager UNKNOWN、016532 relation UNRESOLVED、8条新增关系、12个 manager 字段与全部分类计数保持，不升级为 SOURCE PASS。
