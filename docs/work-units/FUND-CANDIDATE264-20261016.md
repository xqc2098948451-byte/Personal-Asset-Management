# 基金264候选有界法律补证（2026-10-16）

本轮以 `032da207a4a95f61cd87df098030e261a3e33c2e` 为起点，只处理授权264候选及必要支持原件，固定截止日2026-06-30。264/264已核自身主码、法律名称、报告期、投资目标/策略、标的指数/目标ETF及报告所披露历史信号；取得264份HTML、1份集合外支持ETF报告和10份必要法律PDF。**264是发现子集，不能代表完整基金或法律QDII全集，不能排除子集外基金。**

| 口径 | 结果 |
| --- | --- |
| 新有证非目标分类 | 114；仅正面其他指定指数/跟踪价格及独立ETF法律链，不以空白/名称/标签排除 |
| 264内仍可能目标未决 | 150；含主动/多基准不足证、9个境外ETF wrapper、3条递归联接缺口及策略分支保守未决 |
| 新已证 S&P 500 / Nasdaq 100目标 | 0；目标下界仍39（10/29），完整目标数UNKNOWN |
| 法律分类corpus | 84→198；non-target45→159；全国remaining_possible_target_unknown14086→13972，只减114 |
| 自身法律QDII阳性 | 新204，与旧59精确交0，并集263；完整成员仍NOT_CLOSED，其余60不作阴性 |
| 请求 | 正文540＝264view+264HTML+支持2+PDF10；metadata16另计，总556；失败/重试/unfinished均0 |

逐码法律字段、原始URL/hash/锚点、独立counterpart及裁定见[264明细JSON](FUND-CANDIDATE264-20261016-cases.json)及[CSV](FUND-CANDIDATE264-20261016-cases.csv)。主码、内部fundId、报告uploadInfoId分开保存；fundId或平台类别不建立LEGAL_EQUIVALENT。确认30条研究性目标ETF关系，另4条不接受：014424→513060法律名后缀待核；015310→513130、020515→513730、020712→513880仍缺下层境外指定ETF独立法律原件。014424自身目标明确“恒生医疗保健指数”，其非目标分类独立成立，名称边仍pending。9个境外wrapper本身亦保留unknown，不用持仓名、泛指“标的ETF”或本基金基准替代下层原件。

159687的其他指数依据包含自身4.4“本基金跟踪的富时亚太精选指数”及主要被动任务，不声称fundBase定义该指数；境外ETF身份边未因此闭合。513800自身基准字段确有“本基金标的指数为东证指数（TOPIX）”声明，本轮仍因境外链/历史闭合未接受而保守留unknown，不概括所有境外wrapper都缺少字面指数声明。

其他指数的contextual证据采用合取：本基金主要被动跟踪目标＋复制/跟踪策略和风险＋单一无冲突法律指数基准（可加现金）。这不同于基准单项命中。012570经2025概要物理P1–2强化此合取，未声称找到字面“标的指数为…”定义。001668的75%纳指100、008253的15%标普500、015204的45%标普500仍是主动/混合基准，不升格跟踪关系；501312含80%纳指100同样未决。160140主要跟踪写在策略而目标只说相似回报，保守保持unknown。标普医疗、能源、消费、中国指数及纳斯达克生物科技不映射成完整SP500/NDX。160719/320013是黄金价格跟踪参考，未强制编码为指数。

10份补充法律PDF及物理页码见[历史补证](FUND-CANDIDATE264-20261016-legal-history-supplement.json)。006555的旧合同与公告确认2026-08-13才由“浦银安盛全球智能科技股票型证券投资基金（QDII）”改名为“浦银全球智能科技股票型证券投资基金（QDII）”，代码不变；6/30使用旧名，管理人8/12更名另记。共同公告1515773与264自身全法律名精确相交3码：118001、018229、161116；物理P1/P5明确新基准/新合同2026-07-27生效，PDF落款6/27不是即时生效；目录uploadDate和reportSendDate均记6/26，与PDF落款分开保留，不覆盖源日期。三个基金仍unknown。首轮017071报告“7月27日”无年份，6/26合同单独不足；追加申万菱信共同公告1514150后，P2第8行完整法律名及旧新比较式、P1/P4生效条款、P10原因精确连结，正面确认2026-07-27。6/30仍用CELS90%＋现金10%，之后改CELS70%＋中证新能源20%＋现金10%；主动任务仍UNKNOWN，CELS不是Nasdaq100。封存首轮未决记录保留，不回写或冒称当时已证。其他报告选定更名/转型事件原文保留，**未宣称穷尽存续史或全部变更**。

[自身法律QDII阳性补充](FUND-CANDIDATE264-20261016-legal-qdii-positive-appendix.json)仅接受自身同名QDII批准/生效合同、明确适用QDII法律制度或自身额度机制；不凭类别或名称单独判定，不引用目标ETF/持仓法律性质代替本基金。263只是正面已证下界，不能与aggregate342相减证明漏失名单，也不能因此关闭PlanV12前置完整交集。 其中新增204均为strong own法律证据；旧59中strong own仅58，故强自身证据并集为262。018336原继承basis不因本轮被升级，不能称263全部strong own。

15个实际有理由的目录profile共62行（含查询间重叠），加1个20行整页的空终页控制；仅限请求参数/实际返回范围。[原始收据和核验](FUND-CANDIDATE264-20261016-raw-manifest.json)保存556份响应hash、日期和READ_REASON。参数虽名startUploadDate/endUploadDate，窄窗口出现21条uploadDate窗外、reportSendDate窗内的反例，全部实际送出日均在请求范围内；故不称严格上传日期窗口，也不据此推断服务器所有筛选语义。终页offset20返回空、total0，前页total20，源行为原样保留。初始终页total假设及审计字段key/严格上传窗断言已离线纠正，无网络重试，旧计划中upload-window措辞保留为历史草案并由新erratum纠正。空结果只说明该参数查询未取得记录，不证明无历史变更。

根为唯一EID请求者；556尝试与完成一一对应，原始bytes/hash复核，end→start最小5.100073秒，匿名、无cookie发送、无env proxy/自动重定向/重试。302后仅沿实际同源Location发出单独计费请求。无新增其他站点请求。正文540低于2000，默认后续正文队列0；超过2000前须重评，1900总请求点只是研究自设闸门。[范围重评及最小后继输入](FUND-CANDIDATE264-20261016-bounded-reassessment.json)保留12个直接/递归境外未决分类路径及全国关系数据缺口；017071年份已通过本次2请求补证解决；不将原27486条件场景继续当当前预算或数学下界。

完整目标及required OTC数量仍UNKNOWN，未开始全面份额/current刷新。known78、current25/0/27/2/24和原as-of继承，新current0；历史目标/份额graph原197nodes/117accepted edges/78observation links Git blob不改，新候选关系保存在本次独立法律case ledger。FUND_BUSINESS PARTIAL、SOURCE02 NOT_PASS。

债券SOURCE05 NOT_PASS继承，新债券请求/证据/terms/quote POST0；基础设施冻结，66frozen及backend/frontend/ops/.gpt-codex、六STOP refs不变。backend full未跑，1946仅历史同树。Transport/BodyStore NOT_ADMITTED；WU014/016/017/020 NOT_IMPLEMENTED、020 NOT_ELIGIBLE；Scheduler/Cleanup DISABLED；Figma PENDING/WU031..038 HOLD；Release/Deployment NOT_PASSED；Gate8/9 UNCLAIMED；Server NOT_AUTHORIZED。业务语料进展不授予source/runtime gate。

作者时点：fresh independent exact-Work准确性审查待完成；其后仅加审查索引/状态前缀并普通集成main。历史证据body保持原Git blob。最终main/remote equality、clean及受审tree由external `fund-candidate264-evidence-20261016/final-main-seal.json`绑定。[本轮结构化总表](FUND-CANDIDATE264-20261016.json)。
