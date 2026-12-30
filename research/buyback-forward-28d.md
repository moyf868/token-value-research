# 三池回购预测 · 28 天前瞻实验

本机运行，仅读链。北京时间 2026-12-30 04:00 开始，2027-01-27 04:00 停止生成新预测。共 28 个日历时段。开始前的 opening 供核查流程，不计入正式成绩。

[进度](</Users/yifanmo/Library/Application Support/BuybackForward/v1/records/进度.md>) · [剩余预报点](</Users/yifanmo/Library/Application Support/BuybackForward/v1/records/next24h.csv>) · [逐笔对账](</Users/yifanmo/Library/Application Support/BuybackForward/v1/records/comparison.csv>) · [实际成交](</Users/yifanmo/Library/Application Support/BuybackForward/v1/records/actuals.csv>) · [分版统计](</Users/yifanmo/Library/Application Support/BuybackForward/v1/records/scores.csv>)

## 看哪两个成绩

|问题|筛选 comparison.csv|计分|
|---|---|---|
|每天安排一次，能提前知道什么？|version_kind=daily，model=daily|每天首次成功发报起向后 24 小时，同池同秒合并，一对一匹配|
|上一笔到账后重估，能改善多少？|version_kind=trade，model=next，issued 不早于正式开始|只对发出后第一个主池时点计分，若窗口结束仍无成交，记一次误报|

均用前后 60 秒，正式统计取 settlement=final。待对账不算失误。误差为实际减预计，正值代表成交较晚。lead_seconds 是发报到目标点的秒数。比较时注意两组分母不同。每次重排保留完整 24 小时日历，但它们互相重叠，不能将所有版本的命中数相加。窗口跨过实验终点的修订表可能不完整。

## 如何产生预报

|项目|主要证据|时间估计|输入量的含义|
|---|---|---|---|
|SKY / USDS|以太坊 Flapper、V2 Swap、两端转账与储备|最近一天的间隔中位数，核对 Splitter 冷却|当前协议参数推算|
|OLY / ETH|以太坊 V4 池 ID、买入及销毁回执|最近一天的间隔中位数，核对回购合约间隔|上次池内实际支付|
|AVNT / USDC|Base 费用领取、授权、付款、末跳与收币|已识别钱包订单周期，考核历史主池有没有参与|近期主池支付中位数，金额波动大|

以太坊冷却时间按 12 秒向上取整。参数变化、间隔缺失，或历史中位数偏离合约下限超过 60 秒与下限 10% 的较大值时，优先用合约下限。下限不保证成交。AVNT 拆单只算一笔，改道记录在实际成交中。路由无法核实则保留断点，其他池继续。超过两个周期没有新交易时停止外推。冻结 v1 规则，更新观测和参数，不用后续结果改写历史。

## 本地运行

- 当前用户的 macOS 任务 local.buyback.forward28 每 5 分钟读一次。以太坊优先使用团队归档节点，Base 使用公开只读节点。回退节点须核对链 ID 和上一检查点。默认避开最新 3 个以太坊块和 120 个 Base 块，发现变化会延迟。区块哈希不符时等待复核。
- 每天 04:00 起第一次成功检查时发日历，记录实际生成时间。原有 Codex 日更负责复核。电脑睡眠或离线会推迟观察。恢复后按断点补采，积压同批只用最新事件生成有效预测，过时事件记 catchup，不伪造当时预报。缺失整日不会补发旧日历。
- 在应用支持目录内保存 SQLite、逐版本 JSON 和 CSV。以 SQLite 为准，CSV 为可重建视图。第 28 天结束后只收尾对账，最迟再留 24 小时，生成 records/28天汇总.md，归档此次任务配置并卸载定时采集。若一直关机，须下次登录后才能收尾。原有网站日更保持运行。
- 主程序与数据位置为 ~/Library/Application Support/BuybackForward/v1/。项目内代码见 [scripts/buyback_forward](../scripts/buyback_forward/)。源文件和已安装副本分离，编辑仓库不会悄悄更换试验规则。

在项目根目录查看状态及运行离线测试。

```sh
python3 -B -m scripts.buyback_forward.runner --status
python3 -B -m unittest discover -s tests -p 'test_forward*.py'
```
