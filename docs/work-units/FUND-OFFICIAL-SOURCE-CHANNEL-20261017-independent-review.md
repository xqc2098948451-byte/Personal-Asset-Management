# Phase B Fresh Independent Review

RESULT = FAIL

本审查接受“已知78份额、完整当前份额向量UNRESOLVED、SOURCE-02=NOT_PASS”的边界，不要求捏造缺失份额或生产准入。失败原因是两个可定位的来源选择问题。主代理在审查期间停止编辑；审查未发网络请求、未运行会写产物的作者验证器、未修改被审文件。

1. **B-F1 / P1：006480错误响应被标为固定渠道。** MATRIX CSV第114–116行把`fund-person-limit.shtml?fundcode=006480`列为直销资格、申购状态、限额的FIXED；原始响应实际只有`{"ERROR":"查无信息"}`，SHA256为`17a8e86883b1c0da59a44d2d27249216847fd29fafe6de3c10234182c1bb2060`。同卡已有有效exact-code JsonService对象，但URL优先排序选中了错误响应。该URL还被用于2个NAV候选和manifest直销渠道。必须按字段支持与exact identity选择真实来源，或降级并明确缺口，重新生成相关统计。

2. **B-F2 / P1：南方3份额已接受渠道被遗漏，空模板反而固定。** 016452所选旧detail body（SHA256 `63a337ccfe29060c1911c5c7a74649ba21192b738a3fcffd744f34bd3bcae386`）无代码、名称及业务数据，v10也明确记载未hydration，却在CSV第474–476行被3字段FIXED。已接受seed的`known_current/south_three_not_rechecked`已保存2026-10-15官方状态限额页：016452/016453/021000分别为10/10/200 CNY、开放申购，exact行491/492/613；本构建器仅用旧v10，遗漏真实URL并将三份额历史申购/限额写成null。016453及021000共6行被报无渠道。必须接入原捕获记录/逐代码locator及原时点，保留DOM非HTTP原始字节限制，重新判定9行状态；当前10/17字段继续UNRESOLVED。不得套用旧I1000或旧A/C50限额。

独立核查结果：23父基金集合与R2精确相等，SP500=6/Nasdaq100=17；78份额代码、class及currency_form与已接受事实一致；17管理人；1404行=78×18、无重复；2813条缺口，每个未固定项、78个完整性问题及8个缺失精确名称均有记录。70个名称分别来自53个EID对齐列、9个管理人exact code、8个摩根XML exact code。所有当前资格/申购/限额仍明确未决。

已对45个FIXED直销所选body检查application error、空响应及identity，解析其中10个JSON。006480是唯一application-error；000055的errorno=20000同时有Success!和完整exact data，未误判失败。008971的A/C首页文本通过官方法律代码表交叉绑定，未据此制造份额。对其余固定来源，23个EID own table全部重新抽取；两个NAV family独立解析BIFF8/XML；已有6个SOURCE01合同保留，目标3个覆盖、75个已知份额无exact合同；017641半年/年末2个估值日规则与019172工作日规则差异保留。

SOURCE02保持NOT_PASS，backend及治理runtime与base无变更；S&P/Nasdaq/条件FX、费率、规模持仓日期边界及来源职责符合候选/缺口包口径。7个公开API/XML/JS family没有捏造未知MIME、原HTTP方法或provider rate limit。6个新raw body和149个引用文件hash全部核验。全部16个被审B产物、6个new raw、149个引用文件、补充南方证据及主要输入的SHA256见JSON报告。

请完成B-F1/B-F2修复、重算统计与缺口后重新独立审查。任何PASS只可表示渠道候选与缺口包诚实完整，不能表示完整份额向量、当前可买、全部渠道固定或生产准入。
