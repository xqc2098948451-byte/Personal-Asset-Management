# Owner Current-share Activation Policy

“法律配置存在”不等于“当前运营份额已启用”。缺少current activation evidence的legal-only share form不进入Phase B current share input。

这是Owner operational modeling decision，不是对官方法律状态的替代或篡改。权威为本轮原始Owner指令（见JSON内精确SHA256），decision_authority=OWNER_ADJUDICATION。

只在已冻结R4及此前材料范围内使用NOT_PROVEN：不声称所有官方来源均不存在产品、NAV或业务记录，不把未搜到或技术失败转成官方nonexistence/inactivity/termination。本轮不新增任何业务取源。

017028的美元A/C保留为LEGAL_CONFIGURED_NOT_ACTIVATED：legal_share_form_defined=TRUE；exact_share_code_status=NOT_PROVEN；current_activation_status=NOT_PROVEN；current_operational_vector_inclusion=FALSE_BY_OWNER_ACTIVATION_POLICY；termination_event=NOT_PROVEN。代码为空，不猜测；current_active=NOT_PROVEN，不写FALSE，不宣称官方已终止或inactive。

019736使用相同schema，但019738/019739有已知exact code且current_active=FALSE来自R4已接受的现行招募条款；其decision_authority=OFFICIAL_EVIDENCE_INHERITED_R4，不归因于Owner排除规则。两者均不新增termination事实。

全部23parent分为CURRENT_OPERATIONAL_SHARE_VECTOR与LEGAL_SHARE_CONFIGURATION两层。Phase B只消费有exact code、class、currency、current active身份的运营份额。法律配置及未知代码类别留在另一层。

本政策仅适用于本轮研究裁决与Phase B身份输入；没有发布新产品基线或更改生产代码。输入仍需Fresh Independent Review PASS后才批准；Phase B本身始终NOT_PERFORMED。历史日期71 exact/8 upper bounds继续保留。
