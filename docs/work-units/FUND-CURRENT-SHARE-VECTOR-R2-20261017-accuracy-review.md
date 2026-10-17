# Phase A R2 独立准确性审查

reviewer_role = FRESH_INDEPENDENT_REVIEWER
phase = A_R2

冻结清单 SHA256：`a82f874a0317ffabf95794e3b98e26ee7e032bcb6c15c5659c4600250862d7d0`。756/756 文件逐一复算一致；423 个复用 Git blob、237 原始请求收据、163 新请求的内容和取证关联通过离线核对。只读运行 `verify.py --no-write` 得到结构与来源校验 PASS；该结果不构成业务完整性批准。

**verdict = FAIL**  
**PHASE_B_INPUT_IDENTITY_SUFFICIENT = NO**  
**PHASE_B_READINESS = NOT_READY**  
**CANDIDATE_APPROVAL_STATUS = REJECTED**  
**PHASE_B_STATUS = NOT_PERFORMED**

23 个父基金均有当前法律文件及证明记录，但完整枚举只接受20个；019736、017028、160213仍未闭合。原78条当前记录和新015518合计79条已确认精确当前身份，另4条法律记录分别保留：019738/019739已知代码、激活未决；017028 A/C美元现汇代码及激活未决。83行的记录数不能冒充当前有效份额总数。

## 阻断事项

- **R2-F01 / P1**：019738/019739美元现汇法律类别与代码已经证明，但截至冻结取证时当前是否启用未闭合。2024年初始不发售不能推出2026年不存在；现行招募说明书仍保留四类。候选如实保留UNKNOWN是正确处理，但Owner要求的23父基金完整当前枚举因此未完成。
  定位：`docs/work-units/FUND-CURRENT-SHARE-VECTOR-R2-20261017.json` / `parents.019736; additional_legal_share_records[share_code=019738,019739]; CSV LEGAL_SIGNAL_1/2`。
  原始证据：`R0084` / `2be1bf1ffddfb14f2240b289ce7afd55ec43c20a6a05fbca0a56b0ba53a2c068` / PDF page 1 (also repeated page 5): four exact code/name rows; initial RMB-only qualification；`A0173` / `e8d918054e8c8e34f4e48defc05a16163862b6fd12c4da60b87b73be642c7be0` / Fund raising / category settings, physical pages 59-60；`R0083` / `a44c6f003306b99fae06be0009adca1741c1ed3fae470c802e98b60d49ac2af9` / Original effectiveness announcement only lists RMB initial classes；`R0130` / `84416a6297141e795d90ec0e13d5f846904a9804ab5479d4b2000892957ed985` / Current interim legal class observations; no current USD activation/nonactivation proof；`R0163` / `5ae9fbace030e9ca04d7e1c3775d642867fb59b2d9cd38216c1d9cce7cf2dba1` / HTTP403 official public product directory; technical gap only。

- **R2-F02 / P1**：国泰017028现行法律明确A/C各人民币与美元现汇、四类分别赋码，但候选只确认017028/017030人民币。两条美元法律记录代码及当前激活状态均未证；原始发售美元暂不开放仅为初始事实，不能作为当前排除依据。
  定位：`docs/work-units/FUND-CURRENT-SHARE-VECTOR-R2-20261017-parent-closure.csv` / `parent_code=017028; JSON additional_legal_share_records[parent_code=017028]`。
  原始证据：`A0165` / `d36aa414374fff88e259b979b553d78a2654b986de6534cfe9533ab30e79ce33` / Definitions item 67-69: four class/currency slots and four different fund codes；`R0131` / `8cbd5117be86e846a5c65c8fc0a5c6212476639a2cc5953b5499a2f2435c638d` / Original offering / currency settings and initial USD nonopening qualification；`R0102` / `02dfb4af9ecb80109bd26ca902a7da4d415eb0a34cf2aec6f4f282578dd33436` / Original effectiveness announcement initial RMB A/C table。

- **R2-F03 / P1**：160213当前单代码身份可接受，但完整枚举尚缺足够肯定性证明。当前招募说明书的募集与存续段、单一产品对象和目录单一结果并不自动证明现行只有这一类。候选保持UNRESOLVED与Owner标准一致，该未决父基金仍阻断全局23/23准入。
  定位：`docs/work-units/FUND-CURRENT-SHARE-VECTOR-R2-20261017-parent-closure.csv` / `parent_code=160213 / completeness_basis / current_share_code_list_is_exhaustive`。
  原始证据：`A0176` / `e07097780c26e302776b5b40c98022c9ff11a407a04ce79f32620737702488c8` / Current prospectus sections 7-9; no explicit exhaustive current category statement fixed；`A0185` / `4a04b22c56cdff9f12b9cc48d96ffc093524035183b5c92ee4a10f6ebdceb4c8` / Public product object code=160213 / name / liquidated=false。

## 三个 sentinel

- **019736**：当前已证人民币A019736、C019737；美元现汇A019738、C019739法律存在与代码成立，current_active继续UNKNOWN。原始公告的暂不发售只约束初始募集，不能推为当前不存在。COMPLETENESS=UNRESOLVED。
- **040046**：当前A人民币040046、C人民币014978、A美元现钞040047、A美元现汇040048可接受。A0174申购章节六明确“除经基金管理人另行公告，C类基金份额目前仅设置人民币份额”，限定广义分类。C精确历史日期尚未证，当前身份足够。
- **015518**：自身概要和原始业务公告直接证明A美元现汇与精确代码015518，已进入015299的三条当前向量。精确独立创设日UNKNOWN；上界2022-04-20与业务开放2022-04-21分开，未借母基金4月14日。

## 逐父基金裁决

| Parent | Reviewer status | 当前完整枚举接受 | 理由 |
|---|---|---|---|
| 000834 | CLOSED_CURRENT_BUT_HISTORY_PARTIAL | YES | 当前说明书 A/C 类设置与当期精确代码标签相互对应；其他币种未被正面设定为当前类别。C 类独立起始日仍只有上界，不妨碍当前身份，但上界尚未使用已保存的更早公告。 |
| 007721 | CLOSED_EXACT | YES | 当前 A/C/D 分类及人民币业务类别相符；其他销售币种为将来增设条件。D=022523 自2024-11-01，初始 A/C 由成立公告分别列示。 |
| 015299 | CLOSED_CURRENT_BUT_HISTORY_PARTIAL | YES | 当前法条明确 C 美元暂不开通；A 美元现汇 015518 由自身概要和原始代码表直接证明。2022-04-20 法律记录上界与2022-04-21业务开放分开，未借母基金2022-04-14。 |
| 016055 | CLOSED_EXACT | YES | 法律分类明确 A/C 各人民币和美元、I仅人民币；同说明书正式概要标题明确 A/C 美元现汇，结合唯一对应产品代码表，不能只靠一般美元推断。产品页成立生效日期逐类列示。 |
| 016452 | CLOSED_EXACT | YES | A/C/I 及当前人民币类别匹配；其他币种条款是未来开通条件。I 的自身概要明确自2024-03-19增设，未采用较晚费率修订日。 |
| 016532 | CLOSED_EXACT | YES | 当前法律列明五类：A/C人民币、A/C美元现汇、I人民币。原始募集分配表列四初始类；I概要明确2024-07-18生效，7月17日仅送出日。 |
| 017028 | UNRESOLVED | NO | 当前法律明确四类及四套代码，但仅两个人民币代码得到匹配。原始不开放美元条款只证明初始状态；A/C美元现汇当前激活状态与精确代码均未闭合。 |
| 017641 | CLOSED_EXACT | YES | 人民币 A/C、无字母类美元现钞/现汇按法律结构与当前 XML 精确代码绑定；不能把美元份额强行改标 A。原人民币原代码改名A与新C增设日期分开。 |
| 018043 | CLOSED_EXACT | YES | 当前 A/C/D 分类均人民币，其他币种属未来条件。D=022525 自2024-11-01；当前代码和初始A/C日期无跨类借用。 |
| 018064 | CLOSED_CURRENT_BUT_HISTORY_PARTIAL | YES | 当前 C 美元暂不开通，A 美元代码018066的现汇形式可由A0023直接绑定，非凭一般美元猜测。当前三份额可接受；精确初始日未证，但已取证的2023年记录未反映到上界。 |
| 018966 | CLOSED_EXACT | YES | 当前人民币A/C/E与美元现汇/现钞五类相符。现钞余额为零不等于终止；成立公告原已列出两美元代码，当前法律继续保留；E自2024-07-03。 |
| 019172 | CLOSED_EXACT | YES | 当前 A/C 分别设人民币及美元现汇；当前 XML 精确代码/名称与成立公告四类分配表相符，没有另设现钞的当前正面信号。 |
| 019441 | CLOSED_EXACT | YES | 当前法律明确 A/C，人民币类别与官方产品对象精确代码一致；其他销售币种为未来增设条件，非当前类别。 |
| 019524 | CLOSED_EXACT | YES | 当前 A/C/I 三类人民币，I自身概要将022664与2024-11-26合同生效日绑定；母基金2023-10-19并未借给I。 |
| 019547 | CLOSED_EXACT | YES | 当前法律 A/C 两类及当期代码一致；其他币种只在未来开通条款出现，当前法律与后续披露目录未见额外类别信号。 |
| 019736 | UNRESOLVED | NO | 人民币A/C两代码成立及当前身份可接受。美元现汇 A=019738/C=019739 原始发售表明确赋码，现行法律保留；仅初始未发售和后来的人民币观察不能证明当前仍未启用。两条应继续保留UNKNOWN，整体不得闭合。 |
| 040046 | CLOSED_CURRENT_BUT_HISTORY_PARTIAL | YES | 申购章节六中当前C仅人民币的具体条款限制总定义，A美元现钞040047与现汇040048可接受；原2013代码表及法律连续性支持原币种代码起始日。C精确历史日仍未证。 |
| 050025 | CLOSED_EXACT | YES | 当前法条直接说明五类，A/C分别人民币和美元现汇、E仅人民币；各类独立成立生效日期由产品页逐类列出。 |
| 160213 | UNRESOLVED | NO | 当前单代码产品对象和法律历史均支持160213存在，但没有充分肯定性证据证明当前类别穷尽；旧单类结构、目录单一结果和无额外搜索结果不能自动闭合。 |
| 161125 | CLOSED_EXACT | YES | 当前法律为A/C各人民币及美元现汇四类，美元现钞仅未来条件。原始币种代码与2016成立日，加2021同码改A链支持连续代码日期；C自2021-07-19。 |
| 161130 | CLOSED_EXACT | YES | 当前法律为A/C各人民币及美元现汇。原始两币种代码、2017成立日和2021同码改A连续链可接受；C自2021-07-23。当前法律同时明确ETF联接关系，候选因LOF标签未保留该字段，见非阻断发现。 |
| 270042 | CLOSED_CURRENT_BUT_HISTORY_PARTIAL | YES | 当前法条明确A/C各人民币和美元现汇、F仅人民币，五列代码对应可接受。F自2024-08-14，非送出日8月12日；美元A精确日未证，已有更早正面上界未使用。 |
| 539001 | CLOSED_CURRENT_BUT_HISTORY_PARTIAL | YES | 虽释义宽泛呈A/C/D×人民币/美元，D增设的具体法律修订明示仅人民币；当前法律实际类别段分别列A/C/D人民币与A/C美元现汇，与2025-2026完整后续变更目录相符，支持五类，非仅靠没搜到D美元。历史四代码仍只上界。 |

14个CLOSED_EXACT、6个CLOSED_CURRENT_BUT_HISTORY_PARTIAL、3个UNRESOLVED的分类数可接受。六个history-partial父基金的当前身份可逐项接受；这不会放宽全局23/23门槛，也不授权执行Phase B。

## 日期与非阻断精度问题

70条精确日期的证据按份额/币种/代码核对；9条仅上界，另4条法律记录日期未决单列。连续代码币种起始与后来A命名、转型、业务开放分开。易方达原A两币种代码由原始发售表、合同生效日和后来同码改A链共同支持；南方I=2024-03-19、嘉实I=2024-07-18、华泰柏瑞I022664=2024-11-26、广发F=2024-08-14均有同类正面条款。博时十类由产品页逐类“成立生效日期”支持，未泛借母基金日期。

- **R2-F04 / P2 / nonblocking**：三条日期上界仍为保守有效值，但与“earliest positively obtained dated legal/class record”定义不符：018066给2026-05-29，而已保存A0023于2023-05-20送出并明确018066美元现汇（开放日另为2023-05-22）；000055给2026-06-05，而R0138已在2018-10-25增C公告中明示原美元现汇000055；008971给2026-06-30，而A0035于2026-06-03已明示C代码。以上可收紧上界，不能据此推定精确创设日；70精确/9上界分类数不受影响。
  证据：`A0023` / `a8e8bcc242d8095bc102bc193f30c87de88cc0034670a750d03557d6d44c1c33` / PDF page 1: sent 2023-05-20; A code018066 USD spot; business opening2023-05-22；`R0138` / `7715d14efb540d9ce79d24ae42f47a8c37ff7cb392199f6da65e73f6b9a11918` / PDF pages 1 and 3: original A identity; USD code000055 in the 2018-10-25 legal change notice；`A0035` / `1fd02ac29ef6601797b0733bd490e8425e1c8a7f33a172e2ff2dd40b5d893afb` / PDF pages 1-2: sent2026-06-03; subordinate C code008971。

- **R2-F05 / P2 / nonblocking**：161130历史产品形式为LOF，脚本据product_form条件将当前target ETF字段写成NOT_APPLICABLE_OR_SEPARATE_ETF_NAME_LOCATOR_UNRESOLVED。其当前招募说明书明确为ETF联接基金，主要投资易方达纳斯达克100ETF；LOF外壳不排除ETF联接关系。独立审阅未见指数族漂移，但候选字段没有完整保留这项当前关系。
  证据：`R0037` / `d6bf0774e3bee4d15ab5f41f1542c22831293ea373ecbc5f0456cbca56abe86f` / Physical PDF page5: 本基金为ETF联接基金 / 本基金主要通过投资于易方达纳斯达克100ETF; page2 and historical section: 2023-10-17 transformation。

## 来源、技术失败与边界

23个当前own法律章节的指数族与固定SP500/NASDAQ100目标相符，未观察到当前family drift。539001的D仅人民币由具体增设条款、当前法律实际类别段及完整后续目录共同支持，未以单独搜索缺席排除D美元。汇添富美元现钞零余额不作终止。所有78条旧身份保留历史来源，没有观察到可证明的已终止旧份额。

163新请求：2个技术/HTTP失败、3个空HTTP200、3个普通302、0重试；全部400份新旧请求收据使用允许的官方域名。空参数错误与普通重定向不被当作无份额；R0163 HTTP403后该host停止。A0191的原始静态JavaScript仅在IE11兼容代码注释中出现Access Denied，非挑战内容。审查未联网，未执行任何Phase B、直销状态、限额、NAV、adapter、scheduler、运行时或治理修改。

局限：本回执只对冻结证据作独立裁决；当前观察使用各自取证时间；未将所有历史精确ETF代码冒称fresh核验。冻结候选未改；仅追加本JSON与Markdown回执，旧FAIL保持不动。

**NEXT_ACTION = RETURN_TO_OWNER_FOR_TARGETED_SHARE_VECTOR_GAP_REVIEW**

本Revision只解决23个目标父基金的当前精确份额完整性，不执行直销状态、限额或NAV工作。只有当前share identity输入经独立审查证明足够完整后，才允许进入Phase B。
