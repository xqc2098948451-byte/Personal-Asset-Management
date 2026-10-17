# Phase B 第二轮独立审查

RESULT = PASS（限官方渠道候选与显式缺口包）。首轮 FAIL 历史原样保留；B-F1、B-F2 已通过原始证据复核。此 PASS 不代表完整当前份额向量已证明，也不授予 SOURCE-02 生产准入。

- 006480：原始 body 为 `{"ERROR":"查无信息"}`，已从选中渠道排除；有效同代码 BaseInfo 的直销资格、申购状态、限额、单位/累计净值五角色均为 CANDIDATE。
- 南方 016452/016453/021000：直接读取原始 browser tool record trace 1795，逐码匹配序号 491/492/613，开放申购，10/10/200 CNY，生效日 2026-07-09/07-09/07-21，捕获 2026-10-15T10:58:32.612Z。保留 DOM_NOT_HTTP_RAW 限制和 v10 历史个人直销证明；空模板已拒绝，2026-10-17 current 值仍 UNRESOLVED。
- 大成原始 data-value-fund_code=000834 属性及 A/C 各100元 banner，与既有 A000834/C008971 法律映射和直销证明一致；banner/status-only URL 未被选作 NAV 候选。

独立复算确认：23 父基金（S&P500 6、Nasdaq100 17），78 个已知精确代码，17 管理人，78×18=1,404 行矩阵；2,816 条缺口。完整当前份额数未知、完整向量已证明数为0；8 个精确名称仍有缺口。固定 NAV 3 / 缺75，固定直销及状态/限额46 / 缺32。

6 个既有 SOURCE-01 合同全部保留，目标重合仅016452/017641/019172；逐基金披露规则保持差异，包括017641半年/年末次2个估值日与019172次2个工作日。SOURCE-02 = NOT_PASS。runtime、registry、adapter、scheduler 未改。

审查独立重算所有 CSV/JSON 单元格、全部字段统计/缺口/manager families，并读取23份EID原始身份表、46个固定直销所选body、南方BIFF8和摩根XML。核对7个API family的exact binding及官方host，核验151个引用证据文件、6个本轮raw body、19个B产物的SHA256，Phase A的8个绑定哈希仍匹配。第一轮FAIL JSON SHA256：`2560b8f08adaf26cc4b4ff76595e74bdd84581ee2ea01563187f502aa0a14894`。完整文件绑定、字段统计、逐项审查及限制见同名JSON。

本审查未联网，未运行会重写候选的作者builder/verifier/capture。保留的6次新直连记录为S&P403、其余5次200；3次web open/3次find另列，底层请求数不可见。未发现第三方来源、金融登录或认证/反爬绕过使用；浏览器底层cookies/cache等仅能维持原记录的未审计限制。尚需完整份额历史、当前资格/限额、适用法律修订链、日历、recurring terms、adapter/refresh/fail-safe及独立生产准入验证。
