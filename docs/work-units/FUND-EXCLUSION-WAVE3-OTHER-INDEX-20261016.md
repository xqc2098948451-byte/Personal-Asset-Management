# Fund Exclusion Wave3 — Explicit Other Index（2026-10-16）

STATUS = AUTHOR_CANDIDATE_PENDING_INDEPENDENT_ACCURACY_REVIEW
INDEPENDENT_ACCURACY_REVIEW = PENDING

固定父输入 `2791666ca2c0c268bd3d6a656e92f9f4b6e37b47` 的 R2 remaining.csv，7452行/7452唯一primary_code。本轮逐码扫描全部输入；原395仅为路由参照，不是筛选条件。raw官方名称候选分类计数 `{"HANG_SENG_FAMILY":101,"NIKKEI_TOPIX":0,"EUROPE_INDEX":0,"MSCI_FTSE_GLOBAL":48,"DOW_RUSSELL_US_OTHER":0,"SP_FAMILY_NON500":0,"NASDAQ_FAMILY_NON100":0,"OTHER_EXPLICIT_INDEX":574}`，此前395之外新候选331码；候选诊断先保存，未把原始命中直接作为排除。

最终有证排除533码，剩余6919码；排除family `{"OTHER_EXPLICIT_INDEX":411,"MSCI_FTSE_GLOBAL":46,"HANG_SENG_FAMILY":75,"SP_FAMILY_NON500":1}`，证据等级 `{"A":530,"B":3}`。所有剩余码在ambiguous.csv得到一个互斥路由原因：`{"OTHER_INDEX_NAME_NOT_SPECIFIC":214,"TARGET_INDEX_IDENTITY_AMBIGUOUS":3,"BENCHMARK_ONLY":0,"CUTOFF_CONFLICT":184,"OFFICIAL_NAME_CONFLICT":2,"ACTIVE_FUND_DEFERRED":5886,"NO_INDEX_EVIDENCE":630,"OTHER":0}`。这些路由不更改任何既有法律classification。

## 官方证据与身份

沿用已接受R2的不可变名称来源与逐引用exact-code校验；复用其固定Git脚本仅为来源验证，Wave3 cohort唯一读取R2 remaining，不从Wave1、R1或更大集合重建。共核验69747个输入/控制名称引用，固定Git字段与原始CSRC cutoff快照hash、本地主体法律页绑定均校验。每条排除保存全部正式名称、来源字段/定位、明确指数对象、A/B/C证据及SHA绑定；evidence.csv同时保留原始名称命中和自有结构化观察。

A级为官方exact-code正式名称直接给出具体其他指数；B级为已保存官方自有结构化index_name/index_code；C级为已有自有法律标的字段。benchmark-only不能排除。明确指数ETF/联接/指数增强无需完整ETF法律递归；普通主题ETF、主动股票/混合、仅有指数提供商词或没有具体指数的ETF/LOF均保留。

## 截止日与S&P/Nasdaq边界

固定截止日2026-06-30；优先法律截止名，再截止日快照，再无实质冲突的当前名称。R2已经识别的实质冲突继续保留；新出现的明确不同指数身份、联接与直接产品差异、主动/指数、名称与自有结构指数差异也保留，keep_reason=CUTOFF_OR_INDEX_IDENTITY_CONFLICT。无法证明等价的具体别名保守处理，不借新官网资料补齐。

完整SP500/Nasdaq100作为具体identity保护；等权、ESG、低波、风格、行业子指数和Nasdaq下一代100等不因包含目标字符串而保护。独立boundary CSV覆盖全部输入名称或已有字段中出现S&P/标普/标准普尔/Nasdaq/纳斯达克/纳指的代码，也包括benchmark-only出现项，但不把benchmark升级为标的。边界表1码：保护0，其他家族排除1，模糊保留0。无输入命中不代表跳过控制：完整/派生边界另有独立回归，Known39同一规则误排0。

## 控制、守恒与权限

权威Known39重建S&P500=10、Nasdaq100=29，误排0；159个既有NON_TARGET其他指数正控制命中104，代码 `["000071","000179","000369","000614","005051","006327","008163","009225","012570","012804","012979","013127","013171","013308","013402","014424","014438","015282","017894","018336","018432","018523","018577","019102","019454","019670","019936","020621","020743","021044","021539","021583","021633","022121","023034","023073","023242","024055","024148","024166","024393","024772","025661","026206","026534","027765","159100","159118","159188","159202","159220","159329","159502","159519","159529","159557","159561","159577","159607","159615","159688","159740","159741","159742","159750","159822","159850","159920","160416","160924","161124","161126","161127","161128","162415","164705","164906","501021","501029","501310","513010","513030","513080","513180","513210","513220","513260","513290","513310","513360","513400","513580","513630","513810","513850","513890","513970","519981","520500","520520","520570","520590","520920","539003"]`。控制198行在evidence.csv以row_role区分，未加入输入集合。

写出后逐CSV重读：533+6919=7452，交集0、丢码0、新增0、重复0；ambiguous代码集合等于remaining。remaining继承30个字段逐字符串保持、顺序严格为输入减排除。所有排除均无cutoff_conflict、无target_protection，并有A/B/C正证。

已授权git fetch仅核对lineage，origin/main=`a949d88ca81d8994a033aa795a80c85876ac7181`，无drift。独立分支基于指定R2；生产、历史、Wave1/R1/R2均未修改。新增基金数据网络请求0，无官网补证，无push/merge，无渠道分类，无最终目标识别，无自动Wave4。

## 复跑与独立审查

`python docs/work-units/FUND-EXCLUSION-WAVE3-OTHER-INDEX-20261016-classifier.py --self-test` 仅运行身份与门槛控制；默认执行固定数据复跑，`--diagnose`仅生成raw诊断。

独立审查须检查输入/来源、cutoff、S&P/Nasdaq边界、Known39、正控制、守恒、主题/主动边界。作者自证不替代独立PASS；回执绑定作者commit及7个稳定产物hash/bytes（classifier、diagnostic、四数据CSV和boundary）。sealed复跑只更新报告/汇总/manifest，稳定绑定变化即拒绝复用旧审查。manifest覆盖其余全部Wave3产物，自身hash在返回包单列。

NEXT_ACTION = RETURN_TO_OWNER_FOR_WAVE4
