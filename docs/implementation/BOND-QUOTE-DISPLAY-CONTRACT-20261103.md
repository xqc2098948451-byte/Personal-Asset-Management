# 债券行情数值输出合同修复（2026-11-03）

现场只读取得5页229只农行债市宝债券、458侧报价。269948客户买入YTM的持久化值为`0E+51`，数学值是零，但不符合前端普通十进制字符串合同，因此`readQuotes`拒绝整张行情表。采集记录仍在库；该错误与页面“期限结构/久期贡献/DV01贡献尚未持久化”是不同问题。

提交`6571f4f7bb253dae272aeaa2768a67c11ae70cc8`仅在`pam.api.bonds`序列化YTM、修正久期、每百元DV01时复用既有`decimal_string`。不放宽前端校验，不改不可变缓存、hash、输入引用或计算公式；GET不重算、不采集、不写库。

真实合成缓存回归先RED（`0E+50`不等于`0`）后GREEN。相关API/报价定向9项通过，补强计算器别名禁止重算后的新回归单独1项通过；统计存在重叠，不相加。独立离线复核229行1374个派生字段，规范化后合同违规0，数值均严格相等。未重跑全量测试。

精确发布方案为`b962200af17540c7a110392d36f92c70`，plan SHA256 `1ad7dd23b78ec917056fec533fc010f5ef969c16ca6b21af1606906d39ba827f`。新原生目录只替换一个API文件，manifest `5f274a34ef4d5366fc17a54f6970824515f4da53fbc4b63dd16f174a0e5bc18b`；仅web unit前移，Caddy仅在依赖停止时恢复原服务，调度器、原UI/Caddy配置、其余12个unit、DB/schema、来源额度和原S/E保留。方案独审P1/P2均0。实际上线及读回结果须以私有证据目录`D:/Asset Manage/pam-bond-display-contract-20261103`最终回执为准。

19:45:56北京时间实际上线完成，回执`completed=true/error=null/STOP=false`。部署前后均只读运行库5页229只报价，通过原有TypeScript前端解码，269948客户买入YTM输出`0`。web/Caddy已恢复；scheduler PID2355481、租约54未变，原三服务/四timer有效，实际仅web unit文件改变。数据库quick_check=ok/FK0、Caddy/UI配置及其余12unit哈希一致。报价仍为11月2日458侧，不冒充今日采集结果。部署后独立主机监测19:48:06实际为HEALTHY/database OK/integrity PASSED/lease CURRENT，无异常原因；真实登录浏览器完整交互本次未新增验收。

正式40/44、WU042待验收；此修复不增加来源请求、备份/恢复/清理、费用或生产授权，也不等于补齐所有债券统计功能。
