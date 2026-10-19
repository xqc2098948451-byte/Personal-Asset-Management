# Investment Research

投资研究知识库已迁移到独立私有仓库：

[xqc2098948451-byte/Investment-Research-Knowledge-Base](https://github.com/xqc2098948451-byte/Investment-Research-Knowledge-Base)

Repository role: `EVOLVING_RESEARCH_KNOWLEDGE_BASE`

该仓库与 Personal-Asset-Management 产品权威隔离。研究内容：

- 不属于 `PRODUCT_REQUIREMENTS_AUTHORITY`；
- 不自动改变 product / frontend / business / architecture / implementation baseline；
- 不自动改变资产配置、风险阈值或策略默认值；
- 不属于应用 runtime dependency，build / test / deploy 不依赖其实时可访问性；
- 不影响 44-WU / 100-edge DAG，也不新增 Work Unit；已完成 WU 数量仍为 20/44。

研究结论需要转为产品规则时，必须回到 Personal-Asset-Management，通过明确 Owner decision 和适用 BCR / ACR / IPCR；研究 commit 不授予实现、部署或自动交易权限。当前研究资料不构成投资建议。

本次为前瞻 repository separation，未改写源仓库已发布历史。原研究资料仍可从 [迁移前 exact source main](https://github.com/xqc2098948451-byte/Personal-Asset-Management/tree/a245b102057a3cfed59e8ace6cf2a3772913cb23/docs/investment-framework) 追溯；历史回执、旧路径和原审查引用按各自时点保留。

迁移采用 `git subtree split`：原始目标快照 `7d25166d2d59acf8e43c74e7018e5a04b98719fe` 保留 19 笔研究相关提交，12/12 当前文件与源子树逐 blob / SHA-256 一致。目标后续治理提交 `f485b50b5aadef42385765be0801afccde18bd0b` 只补充 README/AGENTS 的独立身份和治理链接，10 份研究正文不改；目标完整历史 secret scan 为零 blocking secrets。
