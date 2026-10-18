# 执行记录与研究边界

1. fetch origin，核对 main=f8755c497314995171a86ea1c009ebcef819b83c、来源提交51e13/0392均存在；main无漂移。原checkout干净。桌面原生worktree工具因chat cwd不是Git仓库返回Not a git repository，随后使用git worktree fallback在本目录建立基于51e13的指定分支。
2. 从最新79行CSV程序筛出27条UNRESOLVED；从historical hosts/managers/requests及R3、GT/WJ日志恢复manager、exact code与host映射。52条既有终态只回归。
3. 正常Resolve-DnsName A/AAAA、socket.getaddrinfo交叉验证，Python ipaddress分类；全部公开后，正常hostname TCP/443连接，保留peer。16host全部通过。没有public DNS override、direct IP、hosts或代理配置修改。
4. 按manager串行访问。deterministic locator先于搜索；本轮搜索引擎查询0。HTTP客户端不继承代理或认证、不保留cookie、不自动跟随重定向，访问前再次验IP，响应peer仍须公网。临时5xx/timeout最多1次retry；本轮此类retry0。
5. 只对27条进行新业务核验。国泰3条直销资格沿用Owner已接受证据，本轮当前exact direct fetch单独保存；动态内容通过嵌入JSON、页面声明的公开脚本与公开XHR检查，无私有API/账户token/登录。
6. 每manager只有一个统一状态源类型，exact份额页面最多各1个。国泰当前公告源为公开info.fund.report目录，限定3个exact code；3个旧form请求是同一目录的代码查询。脚本、公开XHR、原文公告为这些源的有界依赖：3个产品脚本、一次代码目录batch参数校验纠正、已知恢复anchor及两份适用于这3条的暂停原文。未扩展其他份额或遍历全站。
7. 易方达只获取当前交易链：1个已知日期目录、8个exact产品页面、各自literal公开交易状态XHR，另一个此前fake-IP的公开直销页面作访问控制项。没有重新下载法律材料。2个先到达的parent-code请求只用于同code份额，不能覆盖其他6条。
8. WJ仅离线deterministic locator回归、DNS/TCP控制项，以及完整79行中的两条原状态/证据逐字段继承；没有重新研究业务。
9. 只更新DIRECT_SALES_ELIGIBILITY、PURCHASE_STATUS、PURCHASE_LIMIT及ACCESS_DIAGNOSTIC_STATUS对应revision记录；费用、NAV、指数、FX、production代码和配置不变。SOURCE02始终NOT_PASS。
10. 从最终79行重新生成eligible、NAV next-input并exact join SOURCE01；离线守恒/继承/证据hash/网络准入校验；Fresh Independent Review；封存sha256；仅本地commit，不push不merge。

执行命令与源码保存为同前缀capture.py、dns-capture.ps1、build.py、verify.py。DNS脚本为实际已执行命令的可复现保存版本；capture结果已存在时拒绝覆盖，防止无意重复网络采集。
