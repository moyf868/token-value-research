# 全量回购预测 · 28 天本地观察

[实时进度](</Users/yifanmo/Library/Application Support/BuybackForward/universe/records/进度.md>) · [78 个项目](</Users/yifanmo/Library/Application Support/BuybackForward/universe/records/projects.csv>) · [未来 24 小时](</Users/yifanmo/Library/Application Support/BuybackForward/universe/records/next24h.csv>) · [历史回放](../outputs/buyback-universe/history/README.md)

**目标是检验哪些回购在发生前就能预测。** 原三池作为独立对照。扩展组按项目、直接或关联买入、池子分别建模。两组都包含 SKY、OLY、AVNT，汇总时不要把这三项重复相加。

| 看哪一步 | 看哪个文件 | 口径 |
|---|---|---|
| 有无漏采 | [渠道覆盖](</Users/yifanmo/Library/Application Support/BuybackForward/universe/records/coverage.csv>) | 78 个项目，9 条链，81 条渠道，331 个池，334 个渠道和池的组合 |
| 实际买入 | [成交和候选](</Users/yifanmo/Library/Application Support/BuybackForward/universe/records/events.csv>) | 近期 5,000 条。按渠道和交易去重，拆单可出现在多个池的时钟上 |
| 为何不报 | [模型状态](</Users/yifanmo/Library/Application Support/BuybackForward/universe/records/models.csv>) | 无交易、无完整证据、周期不稳、参数不明分开处理 |
| 什么时候买 | [时点](</Users/yifanmo/Library/Application Support/BuybackForward/universe/records/next24h.csv>) · [概率](</Users/yifanmo/Library/Application Support/BuybackForward/universe/records/probabilities.csv>) | 每个模型单独发报，同一个目标时点可能有多个模型 |
| 预测效果 | [每日覆盖](</Users/yifanmo/Library/Application Support/BuybackForward/universe/records/daily.csv>) · [分模型汇总](</Users/yifanmo/Library/Application Support/BuybackForward/universe/records/model_summary.csv>) · [各版评分](</Users/yifanmo/Library/Application Support/BuybackForward/universe/records/scores.csv>) | 仅比较同渠道、同池、同日且已结算的结果，同时看发报覆盖 |
| 需要复核 | [变动线索](</Users/yifanmo/Library/Application Support/BuybackForward/universe/records/changes.csv>) | 最新 2,000 次异常、参数变化、改道或暂缺证据的扫描 |

## 先看监控范围

- 74 个项目有至少一个可自动匹配的池。290 个组合可识别，另外 44 个保留观察。JUP、PUMP 的买方归因、AJNA 的拍卖来源和 EKUBO 的分时结算需要更多证据，这四项只记录线索。LINK、TITANX、X28 的直接和关联成交分开。
- 专用解析按已研究的合约或签名账户核对。通用匹配按已知收款或业务事件查交易，再核对同笔回执里的目标资产转出、池地址或池 ID、成交方向及适用的订单标记。曾在参考回执里出现多认的池先移出。历史正例复核属于规则校验，不能用来估计准确率。
- `verified` 表示通过该渠道的匹配规则。尤其对 `linked`，同笔交易包含相关买入并不能证明所有买入金额都由协议支付。聚合结算、未识别池、新执行器和新增地址仍可能漏记。这里评估的是可识别渠道的时点。
- 每批只在读取成功后前移断点。节点错误保留原进度。已读到但未核实的回执标为 `candidate`，不能用于训练。候选会截断本渠道可用训练历史，与候选重叠的评分窗口排除。待核实记录需另行复核。没有报点不代表预测零笔。

## 本地时钟和模型

北京时间 2026-12-30 04:00 至 2027-01-27 04:00，之后只收尾对账，最迟再留 25 小时。每天 04:00 后首次成功扫描发报，以真实生成时刻为准。预热不计分。macOS 当前用户任务 `local.buyback.universe28` 每小时第 1、6、11 分钟等运行。SKY、OLY、AVNT 只读复用[原实验](buyback-forward-28d.md)。这三项和 RAY、MOR、FWA、TORUS、HYDRA 每 5 分钟检查。其他活跃渠道通常 30 分钟，低频每天一次，发现新匹配后转入活跃组。睡眠、断网和限流会推迟发报。

| 模型 | 用到的信息 | 预测内容 |
|---|---|---|
| M0 | 上一个 24 小时的时点 | 原样后移一天，作朴素对照 |
| M1 | 近一天成交间隔中位数 | 周期型或运营型的时点基准 |
| M2 | 近期加权间隔或操作员重复时段 | 一致性不足时暂缓 |
| M3 | 链上当前冷却、上次执行时间和最近成交 | SKY、OLY、HYDRA、INFX 条件满足时才启用 |
| M4 | 实测余额状态与过去同状态的结算结果 | GONE 看门槛与暂停，HYDRA、INFX 看付款币是否有余额。至少五个同状态结算日后估计全天至少一次的概率 |
| M5 | 最多 14 天的分时段活跃率 | 至少三个完整日、两个活跃日后给出 24 个逐小时概率 |

每天保留 `daily`，新成交更新 `trade`，关键变化记 `change`。同一轮见到多笔时，旧记录为 `catchup`，只按最新已见信息发一份有效修订。不会回填当时没有发出的预报。固定规则，滚动更新可见样本和参数，不自动替换胜出模型。

日历按同池同秒合并，前后 60 秒一对一匹配。修订版的时点只考下一笔，避免重复统计整天的预测。概率按 Brier 分数评估，越小越好，整日与分小时分开比较。已结算、待结算、排除、收尾仍不完整分别为 `final`、`pending`、`excluded`、`incomplete`。同一事件的多个预测版本高度相关，不能把模型发出的每个时点都算作独立样本。

## 复核

[完整 SQLite 账本](</Users/yifanmo/Library/Application Support/BuybackForward/universe/experiment.sqlite3>) 保存所有检查点、实际记录、带原始时间的模型输出和结算结果。用只读连接查看 `versions`、`results`、`events`、`ticks`、`scans` 和 `issues`。CSV 是本地视图。安装副本独立于网页与工作区，配置记录代码和清单校验值。原日更附带检查故障与阶段表现，不上传预测。

[代码](../scripts/buyback_universe/) · [离线逐项表](../outputs/buyback-universe/history/projects.csv) · [原三池记录](</Users/yifanmo/Library/Application Support/BuybackForward/v1/records/进度.md>)

```sh
python3 -B -m unittest discover -s tests -p 'test_universe*.py'
python3 -B -m unittest discover -s tests -p 'test_forward*.py'
```
