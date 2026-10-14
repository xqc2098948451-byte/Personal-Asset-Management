# SOURCE-05：第三轮受限诊断与语义核对

结论 **SOURCE-05 NOT_PASS**，WU-017 未实施。起点 main `83cac02e9c1c0be01270b6e3b041250bbdd8b423`；Architecture V8 / Plan V5 及 Product/Frontend V2 保持冻结。[精确机器矩阵](SOURCE05-wave3-diagnostic-criteria-20261014.json)保留上一轮 13 个准则 ID/required 分类并追加本轮事实。本包仅提交评估记录供 fresh 独立审查，不发布 SOURCE PASS、生产 schema 或 adapter。

## 诊断、修复与唯一真实机会

隔离工具位于 `ops/source05_assessment`，不被应用导入，无网络/写库/BodyStore 能力。19 个字段名旧启发式和六个值模式全部保留，诊断只描述旧遍历顺序的首个触发：固定规则 ID/类别、类型、长度桶、深度、首触发计数及规范化路径 HMAC。每次调用生成 32 字节随机秘密，密钥/明文字段名/路径/值/匹配片段均不输出或保存，HMAC 不作为跨次标识。没有新增高熵检测规则。

初候选 `5dc3e6f` 独立安全审查 FAIL /1：旧 email 正则扫描非命中长字符串呈平方成本，允许的 64 KiB 合成字符串在受控子进程超过 2 秒，初 runner 还会再扫一次。保留原候选、外部 v1 文件及 FAIL 回执；普通补充 `ded8e0806eb21f65a557f44fc7d18d4c65fe05aa` 在每个实际访问 subject 前检查 2,048 字符及累计平方工作量 8,388,608 上限。超预算返回敏感 UNKNOWN/不准入，runner 不再调用 legacy；首触发后未访问的大尾部不会掩盖首触发。这是结构预算，不声称硬墙钟保证，也不是放宽敏感规则。

修复的 long-scalar、累计预算及 runner-skip 回归先红后绿。作者 67 PASS，另 33 subtests；新独立审查重跑作者及 28 项独立 probes 共 95 PASS，另 33 subtests，零实质问题。九个精确文件、48 冻结正文与 b98 backend tree 均绑定。新回执 SHA256 `19ffbc404bb918b60ae5bc130c8d06358c39223093eca5cd41b6629f065eb950`；原 FAIL `d9cb19d94ab97f6c8b90ec16b5b6d41a3285e3048ae22822923026b043dfc92d`。工具普通集成 `d79d0ad46d296431b09fca505077fe6dc591bebb` 后才触网。

唯一真实诊断从 `2026-10-14T06:51:34.422885Z` 至 `06:51:40.293828Z`，固定 quote POST /0002/七字段/quotationDate=2026-10-14，零 detail、零 retry。实际 HTTP 200、严格 application/json、identity、完整 282912 字节。全 DNS 地址公网检查、一次 numeric sockaddr 连接、请求前/TLS 后实际 peer 验证成功；本次动态公网地址见受限 metadata，不是硬编码连接地址。原机会 marker 未重置，新机会消费后不重试。

真实首触发为 **K02 / FIELD_NAME_HEURISTIC**，关联值类型 STRING、subject 长度桶 9_32、深度 3；occurrence_count=1 仅表示首触发，不是完整响应总次数。没有输出字段名、完整路径或原值。**未证明误报**，也未证明真实金融凭据；不凭合成 benign collision 或字段启发式命中断言任一结论。检测规则未改，响应准入停止。

完整响应仅留内存，`raw_body_path=null`，BodyStore writes=0，accepted quotes=0，complete calculation inputs=0。观察到的完整内存 digest 与 wave2/05:14 metadata 相同，不能计新正常发布周期；未留 raw，不能独立重放/重算，也没有可报告的 retained-raw SHA256。该执行 metadata digest 不冒充留存原件或 projection。实际诊断记录 SHA256 `44c8771cc9095a2e95164e96114d5c2cb005c1bcfdace7159344a251279b7c5f`。

## 必需语义与 schema

既有 provider ChinaBond、机构农行/0002、投资者买对应 sellDirtyPrice/卖对应 buyDirtyPrice、全价显示事实保持原评估范围，不重开或反转。

| 必需项 | 本轮结论 |
| --- | --- |
| exact production schema / no-sensitive | 未准入；真实 sensitive gate 先停，页面字段候选仍 `S05-PAGE-FIELDS-CANDIDATE-v1-NOT-ADMITTED` |
| full raw / BodyStore | NOT_RETAINED / 0；未知字段不得放宽，projection 不替代原件 |
| denominator / per100 | UNKNOWN / REQUIRED_BLOCKING，发行面值不是接口报价分母证明 |
| quote currency | UNKNOWN / REQUIRED_BLOCKING，不从中文/债类/惯例推出 CNY |
| request date → returned row business date | NOT_CLOSED；旧页面先填 UI 所选日期再请求，标题不能绑定每返回行 |
| curTimeStr / timezone | 页面表头仅支持“报价时间”显示标签；精确事件、日期/时区仍未知，TIME_ONLY_UNZONED |
| empty / one-sided / suspended / unavailable / stale | 只有旧 UI 空列表及失败保留旧表代码，不是服务端状态或陈旧回传规则 |
| genuine normal cycles | 本次 digest 未变，新计数 0，仍未验证多个真实正常发布周期 |
| holiday / non-trading | NOT_CLOSED，无真实有效样本或接口规则，不从静默推断 |
| transport | 本次 assessment 安全性受审并实际 peer 验证；生产 client 仍未准入/实施 |

另一路只读核对既有官方 HTML，页面原件为 2026-10-13 的 `45067cf0...`，不是新报价 JSON。其精确物理行/UTF8 byte offset 表明日期标题先取所选日期、error 只隐藏 loading 而保留旧表、curTimeStr 直接显示于“报价时间”列；因此更不能将 UI 日期和旧表内容组合成返回行业务日期。所有 10 个细分必需语义仍阻断，新增闭合 0。语义核对 snapshot SHA256 `749e957c4b3cbe51cd40a8dbd68dd97ea4e96e0fc6a13dfd3002de70bf675d79`，6 引用 hash/10 组 byte locator 已重核；没有业务 API/helper 实网或新 cycle/holiday 样本。

当前没有 admitted complete raw 可供定义完整生产 schema。不能自生成 schema 再自证准入、让 unknown catch-all 接受响应，或留存截断内容冒充完整 body。下一步仍须安全且可独立复核的实际触发分类、精确 schema/no-sensitive 证据和全部必需接口语义；本次首触发 metadata 本身不足以证明误报。既有 WU-012 private content-addressed BodyStore/pins 保护保持权威，没有新增 writer。

固定 transport 与所有限制保持：URL/path/headers/trader/额外参数/范围不可由调用者控制；default TLS、原主机 SNI、无 redirect/auth/金融 Cookie/持久 cookie/ambient proxy，2 MiB，Timeout(10,connect=5)，至少 5 秒主机间隔，一机会一连接、不 fallback/重试。同步 OS DNS 不可强行 5 秒打断、外部 ledger 不覆盖旧 PublicHTTP 全局预算的限制继续明示，不冒充生产整合。UDR-005 保持 `USER_ACCEPTED_BOUNDED_NONCOMMERCIAL_USE / RESIDUAL_TERMS_UNCERTAINTY`，非明确来源许可。

backend tree `b98b44f2904151f0aee7996c995145a5fd7147e9` 未变；本轮只增加隔离诊断工具和评估文档，无 backend runtime/adapter、策略、持仓、订单、账户或 QuantLib 改动，无新完整 backend 回归。历史同树 1740 PASS 不改称本轮回归。WU-017 未实施，无 runtime SHA、正式 parser/security/full regression/integration；六验证债码没有成为生产 whitelist。scheduler/cleanup DISABLED；Release/Deployment NOT_PASSED；Gate8/Gate9 UNCLAIMED。
