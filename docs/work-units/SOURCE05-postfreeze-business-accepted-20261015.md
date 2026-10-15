# SOURCE-05 当前业务证据版本

剩余 **9 REQUIRED_BLOCKING**，真实正常发布周期 **0**，SOURCE-05 **NOT_PASS**。本文件仅登记非作者独立审查后的业务事实增量，不授予 transport、BodyStore 或 WU-017 准入。

证据 Work `907a555b1716489298f59acd8b9a84a685b78cf6` 经 fresh exact 独立准确性审查，零实质问题；[回执](reviews/POSTFREEZE-SOURCE05-business-review-20261015.json) SHA256 `9ade5f199f125ddcb3e72c8c43420e2b5da83d7a4239694617843775088c8910`。作者原包中的 10 blockers / currency UNKNOWN 保留为创作时点，不作回写；[本版机器记录](SOURCE05-postfreeze-business-accepted-20261015.json) 前瞻登记新裁定。

S05-R04 接受 **CNY**，仅适用于当前 ChinaBond 固定 POST、农行 `0002`、`cashBondList.buyDirtyPrice/sellDirtyPrice` 的现券全价报价及 ABC2026-1 规则范围。证据链为固定接口字段到现券区域的直接渲染、ChinaBond 同产品 FAQ 对承办行网点同报价的说明、农行现券买卖人民币及双边报价规则、2026-02-05 生效公告。这是明确的官方组合推论，不来自市场惯例、面值单位或结算账户币种。

银行规则与公告的证明层为已保存、校验并由 reviewer 独立复核的官方工具文本，未声称本地银行 PDF 原件获取成功。旧 FAQ 原件和报价 HTML 原件另有精确 hash/定位。接受不要求银行法律文本点名 JSON 字段，也不证明所有历史日期或未来版本持续适用。

| 准则 | 本版状态 |
| --- | --- |
| 币种 | CNY，当前精确 scope 已接受 |
| 行业务日 | UNKNOWN_NULL_ONLY_OBSERVED |
| 请求日期绑定 | NOT_PROVEN |
| curTimeStr 时区 | TIME_ONLY_UNZONED |
| 空/无报价 | UNKNOWN |
| 单侧报价 | UNKNOWN |
| 暂停/不可用 | UNKNOWN |
| stale/previous | UNKNOWN |
| genuine normal cycles | 0 |
| holiday/non-trading | UNKNOWN |

不得由币种推断行日期、时区或 FRESH。其余九项仍须精确官方语义或通过独立准入路径的合格观察；已 STOP 的 transport 不能用于补证。SOURCE05/BodyStore/transport 均不因本业务证据版本通过，scheduler/cleanup 与系统 Gates 状态不变。
