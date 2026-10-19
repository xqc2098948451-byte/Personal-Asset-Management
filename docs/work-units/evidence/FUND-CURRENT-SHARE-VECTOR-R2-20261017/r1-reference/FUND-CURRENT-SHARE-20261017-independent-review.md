# Phase A 独立审查

**PHASE_A_REVIEW = FAIL**。必须停止，禁止进入 Phase B。

Reviewer: `FRESH_INDEPENDENT_REVIEWER`；Phase: `A`。
输入清单 SHA256：`2107d9e3258e37109a9cc2e045c307bb470356c8e9b76f86915bcea7e0395c5e`（455 个文件全部匹配）。

FAIL因局部枚举对齐断言与证据不一致及潜在份额缺口遗漏；并非因完整份额全集仍为UNRESOLVED。用户§13允许部分current集合在PASS后进入B，但当前未获PASS。

## Findings

### A-01 [P2] 法律材料中尚未对齐的美元份额未进入枚举缺口，且被标为已完整对齐

文件：`docs/work-units/FUND-CURRENT-SHARE-20261017-observations.json`；定位：parents.019736.enumeration_proof_status / enumeration_assessment / required_attribute_gaps; discovery_candidates; related parents.040046。

019736 当前向量仅包含 A/C 人民币019736/019737，却将枚举证明标为 CURRENT_FULL_LEGAL_CATEGORIES_RECONCILED，唯一缺口为生效日，遗漏法律明示的 A/C 美元设置与当前开通状态/精确代码之间的证据断层。040046 的法律定义同样涵盖各class美元份额，向量只有A美元现钞/现汇与A/C人民币，C美元是否实际开通也未解释。这里不主张这些潜在份额已实际存在，更不能猜代码；应像017028一样保留候选及明确未决。整体UNRESOLVED并不能使“仅日期未决、法律类别已完整对齐”的局部断言成立。

追加明确的潜在USD份额枚举差异、开通/非开通及代码未决，撤销无证据支持的完整对齐标签；或以现有官方材料精确证明没有对应有效份额。保留旧候选和本FAIL，修订候选须另行审查。

- `A0173` / `docs/work-units/evidence/FUND-CURRENT-SHARE-VECTOR-20261017/e8d918054e8c8e34f4e48defc05a16163862b6fd12c4da60b87b73be642c7be0.txt` / PDF physical page 14, definition 68：在每一份额类别内，本基金根据认购、申购、赎回所使用货币的不同，再分为人民币份额和美元份额
- `A0174` / `docs/work-units/evidence/FUND-CURRENT-SHARE-VECTOR-20261017/d5e5a2859370494d135ee0f9bab59c0f6bf9b0200ebdb97dd5516112e19ca063.txt` / PDF physical pages 13-14, definition 55：在每一份额类别内……以美元计价并进行申购、赎回的份额类别，称为美元份额

### A-02 [P3] 015518已由精确代码资料概要证明美元现汇，输出仍称形式未固定

文件：`docs/work-units/FUND-CURRENT-SHARE-20261017-prepare.py`；定位：lines 80-81; observations shares.015518.currency_form; vector row 015518 and parent 015299 gap。

2026-05-29送出的官方产品资料概要把015518与A（美元现汇）直接绑定；当前管理人A0101另证同代码A美元仍存在。候选的 USD_SALES_FORM_NOT_SEPARATELY_FIXED 和 cash/spot form not separately fixed 与已采集正文不符。精确起始日期仍可保持UNRESOLVED，不应借用父基金成立日。该保守字段未扩大current/eligible集合，故单独不阻断，但应修正。

以A0182补齐currency_form=SPOT或现有规范等价值，并移除现汇形式缺口；保留独立生效日期未决。

- `A0182` / `docs/work-units/evidence/FUND-CURRENT-SHARE-VECTOR-20261017/38e7c3abe9ace0719ec686d054c5583b8f9adde818333cdf64f708cb9e84a126.txt` / 产品概况 / 下属1级基金的基金简称、交易代码：华夏纳斯达克100ETF发起式联接（QDII）A（美元现汇）；015518

## 已核实事实

- 独立读取用户指令、项目治理、plan及prepare/build/verify/capture脚本。
- 从R2 CSV重算14170总记录、23精确parent集合=6 SP500+17 NASDAQ100；与候选parent集合完全相等。
- 78旧share_code集合及逐字段prior_share_record全部保留；79条唯一代码，78 UNCHANGED_KNOWN_SHARE+1 NEW_CURRENT_SHARE(015518)，没有静默删除。
- CSV全部79行逐字段与JSON一致；delta计数与current集合一致。
- 运行verify.py全部断言PASS，唯一validation.json写出以进程内Path.write_text拦截抑制，未修改候选验证文件。
- 重新校验review-input manifest全部455文件SHA256；144继承证据路径的当前内容哈希与inventory actual_sha256全部相符。
- 237收据：229 HTTP200、3 HTTP405、3 HTTP302、2技术失败；URL不重复，所有raw/text哈希正确；全局串行、最短start间隔5.200044秒、retry=0、无金融登录/账户Cookie复用。域名均为允许管理人及EID域。
- A0191原始JS确含core-js的IE11 Script Access Denied注释；local false-positive分类合理，收据保持不变。
- 逐份额检查当前精确代码与名称绑定：EID净值日报的对应代码标题及2026-10-15日期、管理人产品标题/代码、摩根XML精确FundCode及2026-10-15日期、汇添富产品目录href、广发五列表格及后续公告、嘉实美元产品概要。此次检查未发现79个current身份中虚构代码或跨class借证。
- 015518由A0101当前管理人页面与A0182精确代码概要支撑，是新发现旧遗漏，不表示2026-06-30以后新设；历史原件未重写。
- 016055：A0162物理页12定义58完整列明A/C人民币和美元、I人民币；A0007及对应代码产品页独立列明五代码和2022-07-26/2025-05-12类起始日期。
- 050025：A0175物理页9-10基金份额分类完整列明A/C人民币及美元现汇、E人民币五类；A0008及对应代码页面独立列明2012-06-14/2018-06-07/2021-09-07/2023-07-04类起始日期。两项CLOSED有实质证明。
- 19个有法律正文parent的类别条款作针对性核对；摩根017641美元类别未强行套用A字母，汇添富美元类别与人民币A/C/E分离。国泰017028美元是否开通及代码明确列为未决。
- 68行effective_from仍未决；21个parent及完整份额全集均UNRESOLVED。终止记录保留分支存在，但本轮零终止，未以HTTP失败或搜索无结果判断终止。
- 目标漂移0仅为已观察材料未发现漂移；270042/161130当前精确联接关系明确UNRESOLVED，其余target_etf_code部分仍继承，不能解释为全部fresh ETF代码闭合。
- 抽取内容复核：A0173/A0174/A0162/A0175关键页直接从raw PDF再提取与保存正文一致；A0182/A0101/A0007/A0008/A0234/A0235/A0103/A0157从raw HTML再提取语义一致。个别EID文本有Windows换行造成空行差异，不改变内容。
- 7个baseline输入与Git source freeze blob一致；SOURCE01六合同哈希不变，backend/frontend/.gpt-codex相对source freeze无diff，git diff未发现旧tracked文件改写。
- 本审查没有进行Phase B资格/申购状态/限额判断；未使用网页中的第三方收益组件作为身份判断来源。

## 边界与限制

- 离线独立审查：未联网刷新远端main或官方页面，仅确认本地origin/main指针与预期一致、所保存请求材料；不承诺审查结束后的站点状态。
- 结构、哈希与全部current代码绑定检查覆盖全量；法律全文为类别/目标等相关章节针对性复核，不声称逐字读完所有法律文书。
- 未证明所有未枚举潜在class均不存在，也未宣称79为完整当前全集。
- 终止机制仅静态检查生成逻辑及零终止守恒，未在候选中注入虚拟终止记录。
- FAIL回执是本冻结候选的不可变审查事实；任何后续修复不应覆盖本回执。
