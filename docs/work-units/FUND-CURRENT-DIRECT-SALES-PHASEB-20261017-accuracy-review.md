# FUND CURRENT DIRECT SALES — PHASE B 独立准确性审查

裁决：**PASS**。仅批准冻结候选的逐码研究分类、证据保全及七条 eligible/NAV-next 过滤结果；不表示直销全集闭合或生产准入。47条未决仍须回Owner gap review。

源 main：`a949d88ca81d8994a033aa795a80c85876ac7181`；R5/审查期间HEAD：`55b734b0d1f105f1319019bac2cf4b9f32a23b87`。治理：MANUAL_GIT_GOVERNANCE。

冻结清单：`FUND-CURRENT-DIRECT-SALES-PHASEB-20261017-sha256.json`，SHA256 `8d89b2a4992d9fa35d54f2b50fa73fbe7b4938f2921dbecb002c2c01846c66d2`；路径相对仓库根，1150个文件全部匹配（961上游、181本轮、8依赖），清单不含自身。
候选JSON SHA256 `9a5466a51001c6014b928730e3b570b9a19f50416975b6268bb97b654df4db70`；R5输入SHA256 `59cce712ce081ec05d696bd6f09e598f974c7e6bed238ea7b1ffb4ba3513baef`。候选PENDING字段保持原样。

|指标|结论|
|---|---|
|输入/唯一代码/管理人/parent|79 / 79 / 17 / 23|
|可购/暂停/不符/未决|7 / 23 / 2 / 47|
|可购依据|OFFICIAL_CURRENT_POSITIVE 7；absence-rule 0|
|SP500：可购/暂停/不符/未决|0 / 8 / 0 / 13|
|NASDAQ100：可购/暂停/不符/未决|7 / 15 / 2 / 34|
|申购OPEN/LIMITED_OPEN/暂停/CLOSED/未决|0 / 7 / 23 / 2 / 47|
|限额已解/未决|27 / 52|
|parent互斥状态：全部可购/部分可购/无可购/有未决|2 / 1 / 6 / 14|
|SOURCE01合同/eligible精确覆盖/需NAV来源|6 / 1（016452）/ 6|
|NAV-next行数|7|
|SOURCE02业务/准入状态|PARTIAL / NOT_PASS|
|守恒|7+23+2+47=79；重复/缺失/多余均0|

parent互斥状态优先标HAS_UNRESOLVED_SHARE；若只按可购数量统计，则20个parent没有可购份额，其中14个含未决。这两个口径不混淆。

批准的七条均为人民币、LIMITED_OPEN：`000834`、`008971`、`014978`、`016452`、`016453`、`021000`、`040046`。eligible CSV SHA256 `c9bea80aa4a4ff9ac8b78c7b30affea8828a8ac67db835cd2b7f349905311ae0`。仅016452有现存SOURCE01精确合同。

限额27条已解包括23条全暂停N/A、2条本轮渠道不符N/A和华安2条单日单账户5元；52条未决包括47条整体未决与南方3条、大成2条正数cap但范围不全。后五条有明确普通申购正面与正数额度，足以分类可购；周期/账户聚合仍不能形成完整可执行规则，gap保留，不继承旧限额scope或推无限额。

## 管理人逐组裁决

- **万家基金管理有限公司**（019441,019442）：019441/019442的fundState回包fundcode为空；declarestate=1不能补足exact binding，生命周期statusStr与模板购买控件不能授予普通申购。 证据：`B0018/B0019/B0053/B0065/B0066`。
- **华夏基金管理有限公司**（015299,015300,018064,018065,018066,015518）：六个exact当前页均明示暂停申购。015518另由R0086物理p1绑定美元现汇代码、p2明确管理人自身直销美元申购，配A0161个人直销条款；未借人民币或2022历史开放充当当前。018066由A0168自身人民币/美元申购及个人直销条款支持。 证据：`E0014-E0019/E0038-E0042/E0070; A0161/A0168/R0086; B0002/B0020-B0024`。
- **华安基金管理有限公司**（014978,040046,040047,040048）：040046/014978各自当前exact页普通申购限额5元，单日单账户，独立于开放定投。040047/040048以2026-09-18现行招募p62个人外币直销禁止及p106电子平台属于直销机构联合支持当前结构性不符；当前USD页--本身不作负面。CLOSED仅限本轮个人自身直销，不代表份额终止、代销关闭或永久不可修订。 证据：`E0012/E0013/E0061-E0065; A0174 p62/p106/p155; B0003/B0025-B0027/B0062`。
- **华泰柏瑞基金管理有限公司**（019524,019525,022664）：公共DNS地址预检失败，无完整替代当前路径；不能转成销售负面。 证据：`B0004`。
- **南方基金管理股份有限公司**（016452,016453,021000）：016452/016453/021000在当前统一表各有独立fundCode，sgStatus=1经公开UI映射为开放申购；限额10/10/200元，生效2026-07-09/07-09/07-21。H0001 p2逐列列明A/C/I及本公司直销个人，只作历史资格。当前账户/周期聚合未充分说明，三条限额仍未决，旧1000元及其scope不补入当前。 证据：`E0032-E0035/E0057; H0001 p2; B0005/B0028/B0054/B0064`。
- **博时基金管理有限公司**（006075,013425,013499,016055,016056,016057,016058,018738,024237,050025）：十个exact页逐码明示暂停申购，且同页销售对象含个人、销售机构明确博时自身。USD、E、I均有各自exact页，不借兄弟份额；通用购买按钮不能盖过暂停。 证据：`B0006/B0029-B0037; each exact page sales-object/selling-institution/status sections`。
- **嘉实基金管理有限公司**（016532,016533,016534,016535,021838）：目录仅身份/NAV，产品路由301未跟随，公告shell的通用销售文案没有exact普通申购状态；未使用absence-rule。 证据：`B0007/B0038/B0061`。
- **国泰基金管理有限公司**（017028,017030,160213）：017028/017030/160213 exact buyDisabled=true且forInstitution=false，不能识别暂停或渠道性质，也未闭合个人自身直销资格；e主机DNS失败及www三条404均不能构成结构性排除。 证据：`E0036/E0037/E0069; B0008/B0039/B0055/B0067-B0070`。
- **大成基金管理有限公司**（000834,008971）：官网当前li[data-value-fund_code=000834]明确A/C各限额100元并有普通立即申购动作；R5绑定A000834/C008971，属于公告明确覆盖两个列明class，不是从A开放推C。A0159 p151明确个人通过官网/移动平台申购。横幅为当前官方正面但未陈明周期/账户聚合，两条限额范围保留未决；B0040模板不增添授予。 证据：`E0001/E0002; A0159 p151; B0009/B0040`。
- **天弘基金管理有限公司**（007721,007722,018043,018044,022523,022525）：HTTP200原件为aliyun WAF challenge；原收据保留，由追加审计标记stop。无绕过/重试，不能算业务成功。 证据：`B0010; content-classification-audit.json#/B0010`。
- **宝盈基金管理有限公司**（019736,019737）：TLS失败只保留未决；019738/019739法律配置继续排除于79输入之外。 证据：`B0011; R5 activation policy`。
- **广发基金管理有限公司**（000055,006479,006480,021778,270042）：HTTP405后停止该host，无完整替代当前路径；五份额未决。 证据：`B0012`。
- **建信基金管理有限责任公司**（012751,012752,012753,023422,539001）：fundList/detail绑定身份但无普通申购/限额业务状态；不把NAV/产品目录当销售状态。 证据：`B0013/B0041/B0056/B0071`。
- **招商基金管理有限公司**（019547,019548）：2026-10-14公告explicit019547/019548均暂停申购，当前C产品公告索引仍列此公告。覆盖2026-09-02自身直销10元旧限额；旧公告仅支持直销资格，通用购买/限额widget不能授予可购。 证据：`E0053-E0056; A0172; B0042/B0043/B0057`。
- **摩根基金管理（中国）有限公司**（017641,017642,017643,019172,019173,019174,019175,019305）：八份额当前父页/公开脚本只有通用购买与最低额，未闭合exact ordinary current及个人币种渠道；未请求NAV XML或私有App接口。 证据：`B0015/B0044/B0058/B0063/B0075`。
- **易方达基金管理有限公司**（003718,003722,012860,012861,012870,012871,161125,161130）：个人页面、日历/暂停提醒及购买控件未绑定各exact普通申购状态。历史直销中心暂不开通个人外币条款仅限定中心，不能扩展为全部自身电子渠道的结构性失败；八份额未决合理。 证据：`B0016/B0045/B0046/B0059/B0073/B0074; retained R0020/R0037`。
- **汇添富基金管理股份有限公司**（018966,018967,018968,018969,021773）：B0076原始PDF p1-p4明确人民币A/C/E、美元现钞/现汇五代码自2026-09-24全暂停，恢复另行公告，当前公告列表保留该最近业务公告。H0002 p83明确A/C/E及美元线上直销申购，配p69个人销售对象/p136自身直销；不用p75认购段代替当前申购状态。 证据：`E0046-E0050; H0002 p69/p81/p83/p136; B0060/B0076`。

## 原件、定位与引用补强

全部70项registry引用固定于候选JSON `#/evidence_registry`，该候选SHA已绑定；69项非视觉quote独立从raw PDF/HTML/JSON复核。H0001另直接视觉核对已保全p2渲染图。E0047跨页的`[PDFPAGE76]`只是衍生页标记，移除该标记后与原PDF相符。

- `A0174`（E0012,E0062,E0064）：`docs/work-units/evidence/FUND-CURRENT-SHARE-VECTOR-R2-20261017/r1-reference/d5e5a2859370494d135ee0f9bab59c0f6bf9b0200ebdb97dd5516112e19ca063.body`；SHA256 `d5e5a2859370494d135ee0f9bab59c0f6bf9b0200ebdb97dd5516112e19ca063`；physical p1, p62 (printed61), p106 (printed105), p155。p106将电子交易平台列在1、直销机构下，解决p62限制是否仅线下中心的疑问；接受当前结构性排除，不使用--作负面。 短引：“直销机构不开通个人投资者外币申购业务以及美元现钞申购业务”。
- `H0002`（E0046,E0047）：`docs/work-units/evidence/FUND-CURRENT-DIRECT-SALES-PHASEB-20261017/historical-direct/3bc64a31188955503fb630a803c4c321b85354f7a4ad1884298bce9682476722.body`；SHA256 `3bc64a31188955503fb630a803c4c321b85354f7a4ad1884298bce9682476722`；physical p69/p81/p83 (printed77)/p136。p83补强E0047的p75认购定位；p81列人民币A/C、美元以及E的日常申购开放历史，p83给各币种线上直销申购规则，仅证明资格。 短引：“通过基金管理人线上直销系统申购的单笔最低金额为1美元”。
- `H0001`（E0032）：`docs/work-units/evidence/FUND-CURRENT-DIRECT-SALES-PHASEB-20261017/historical-direct/4a42cf22e5b2ad0dcf515a5f24c3fa9362122f5166adcc7753af33880987f2f1.body`；SHA256 `4a42cf22e5b2ad0dcf515a5f24c3fa9362122f5166adcc7753af33880987f2f1`；physical p2: exact-code columns, note, sections2(1)-(3); retained rendered PNG visually inspected。原raw52108字节及视觉衍生物保全；历史HTTP元数据UNKNOWN不伪造200；旧1000元不是当前限额。 短引：“本基金此次调整仅针对本公司直销渠道个人投资者”。
- `B0064`（E0033,E0035,E0057）：`docs/work-units/evidence/FUND-CURRENT-DIRECT-SALES-PHASEB-20261017/01536dda520c6a48855c775abf6e30ad96b4dfb1ef110e602ed491c25f7a7290.body`；SHA256 `01536dda520c6a48855c775abf6e30ad96b4dfb1ef110e602ed491c25f7a7290`；data.currentDate and data.fundlist[fundCode=016452|016453|021000]; B0028 mapping; B0054 public endpoint definition。公开匿名空form只读POST，currentDate2026年10月17日；普通sgStatus与dtStatus区分。
- `B0009`（E0002）：`docs/work-units/evidence/FUND-CURRENT-DIRECT-SALES-PHASEB-20261017/c9c1d085a41b977c3bc55a90ba749c09881cbb238a1f011a0309251a9b26100a.body`；SHA256 `c9c1d085a41b977c3bc55a90ba749c09881cbb238a1f011a0309251a9b26100a`；li[data-value-fund_code='000834'] .p1 and ordinary purchase anchor。当前明确A/C共同列示正数cap，不借A状态；周期与账户聚合仍未决。 短引：“A/C各限额100元，支持日定投”。
- `A0159`（E0001）：`docs/work-units/evidence/FUND-CURRENT-SHARE-VECTOR-R2-20261017/r1-reference/6e43ea3e60c3b986e5e695bf9f467357def21d6d6ade4eb84f3db503e48b2dcb.body`；SHA256 `6e43ea3e60c3b986e5e695bf9f467357def21d6d6ade4eb84f3db503e48b2dcb`；physical p151。个人官网/移动平台申购资格；与当前横幅组合，历史招募不单独证明当前开放。 短引：“本基金管理人已开通个人投资者网上交易业务”。
- `R0086`（E0016,E0017）：`docs/work-units/evidence/FUND-CURRENT-SHARE-VECTOR-R2-20261017/999922dad3b5b376858243e1be8a427cd1a353cde39981309c36ca4b5c5e82dd.body`；SHA256 `999922dad3b5b376858243e1be8a427cd1a353cde39981309c36ca4b5c5e82dd`；physical p1 exact015518/USD; p2 manager-own USD subscription。015518历史资格单独闭合，不从人民币份额借证；2022开放日不冒充当前。
- `B0042`（E0055）：`docs/work-units/evidence/FUND-CURRENT-DIRECT-SALES-PHASEB-20261017/e74bbec6e50ad1c5a1aeb1a802ef218ed07ba82cfc526e033fcdbf240bbecb47.body`；SHA256 `e74bbec6e50ad1c5a1aeb1a802ef218ed07ba82cfc526e033fcdbf240bbecb47`；notice table and section2; effective2026-10-14。019547/019548全暂停覆盖旧直销10元。
- `B0076`（E0048,E0049）：`docs/work-units/evidence/FUND-CURRENT-DIRECT-SALES-PHASEB-20261017/a0f00484caea28014183b8fc58489289de210bfc1c3525595baf0ddb9ae30973.body`；SHA256 `a0f00484caea28014183b8fc58489289de210bfc1c3525595baf0ddb9ae30973`；physical p1 effective date; p3 five-code aligned columns; p3-p4 restoration notice。五份额全暂停，不借currency/E；B0060为当前公告版本检查。

## 时效、网络与范围

逐码保留checked_at/current_check_cutoff/source_retrieved_at/明确生效日。当前抓取窗口为2026-10-17 13:15:20–13:30:20 UTC；没有独立业务状态日期的页面如实标NOT_PUBLISHED，未以NAV 2026-10-15替代。H0001历史HTTP状态未知如实保留；历史法律资格不充当当前可购状态。四个未启用美元法律配置未进入79行。

76次有界官方source attempts：67完整非WAF HTTP200、8失败、1未跟随301；73次实际HTTP响应、retry0。失败分解：DNS公共地址预检2、TLS1、405一条、404三条、HTTP200 WAF一条。被标stop的host无后续请求；三个404为不同exact路径。最小host间隔5.200239秒，cifm共享root30.101226秒；2MiB、公开DNS/peer、TLS、trust_env=False及无账户cookie复用约束成立。search/第三方/金融登录/私有App请求均0；审查者新网络请求0。Git lineage fetch另计。HTTP200只说明传输成功。

矩阵R2只更新三销售组并投影R5身份。其余14组1092条JSON记录逐字段完全相同；CSV的identity_parameters 1092格、field_value_or_scope 272格仅JSON分隔空白变化，json.loads规范化后原字段业务差异0，不能称CSV单元格字节完全相同。旧非销售gap2189行原六字段完全保留；新015518仅四相关矩阵组，九项非销售来源缺口另列。NAV、费用、指数、FX、生产adapter、scheduler及SOURCE02准入均未升级。

## 验证与遗留

`python.exe -B -X utf8 FUND-CURRENT-DIRECT-SALES-PHASEB-20261017-verify.py --no-write`返回0及OFFLINE_CURRENT_SALES_SCOPE_AND_PROVENANCE_PASS。另独立核对1150冻结哈希、原件quote/视觉页、182新增暂存blob与磁盘字节、统计、网络及保护范围。未重建、未运行默认verify、未stage/commit/push/merge；HEAD与逻辑暂存路径/mode/blob保持不变。索引物理哈希在只读Git检查期间变化，属stat缓存层差异，未进行物理索引恢复，不将其描述为索引字节未变。

无阻断性准确性发现。两个非阻断观察已明确：H0002引用以同一原件p83申购条款补强，原E0047 p75属认购；矩阵CSV仅JSON空白序列化变化。业务遗留仍为47条直销未决、5条限额范围未全解，以及另阶段生产验证。

NEXT_ACTION = **RETURN_TO_OWNER_FOR_DIRECT_SALES_GAP_REVIEW**。

“本轮以R5批准的79条当前运营精确份额为固定输入，逐份额核验管理人官方直销资格、当前申购状态和限额。只有CURRENTLY_AVAILABLE份额进入下一阶段NAV来源闭合；暂停、不可用和未决份额均不会提前建立生产NAV adapter。SOURCE-02仍保持NOT_PASS。”
