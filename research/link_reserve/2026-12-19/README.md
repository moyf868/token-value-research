# LINK 储备采购核对

2026-11-20 至 12-19（UTC）共 108 笔采购，花费 4,046,011.70 USDC，购入 503,706.917626715639584704 LINK。同一时期另有 57,139.42 LINK 直接转入。四次储备入账合计 560,846.337626715 LINK。年化计算只取采购支付金额，按 DefiLlama 的以太坊 USDC 合约日价（UTC 零点前后 1 小时）折算，本期合计 4,044,481.86 美元。储备入账估值与采购支付额不能相加。

| 执行日 UTC | 交易数 | 支出 USDC | 购入 LINK，四舍五入到两位 | 另行转入 LINK |
|---|---:|---:|---:|---:|
| 11-26 | 34 | 1,013,821.73 | 109,635.02 | 12,815.34 |
| 12-03 | 9 | 1,010,560.02 | 122,037.82 | 12,644.65 |
| 12-10 | 35 | 1,010,220.27 | 136,697.68 | 15,439.71 |
| 12-17 | 30 | 1,011,409.68 | 135,336.40 | 16,239.72 |

[逐笔采购](link-purchases.csv) · [各类转账](link-executions.json) · [原始响应](link-ethereum.jsonl.gz) · [复核脚本](verify_link.py)

## 链上归属

[Chainlink 官方公告](https://chain.link/blog/chainlink-reserve-strategic-link-reserve)给出[战略储备合约](https://etherscan.io/address/0x9a709b7b69ea42d5eeb1cebc48674c69e1569ec6)，也说明收入可能直接以 LINK 支付。[官方技术说明](https://chain.link/blog/payment-abstraction-svr-fee-conversion)描述了 FeeAggregator 与 Reserves 的职责。其他相关地址由链上转账反查，并用合约的 typeAndVersion() 在区块 26651288 复核。

- [0xd6e3…e78f](https://etherscan.io/address/0xd6e39d42acee7abcc460e6ea78a0844a0980e78f) 返回 Fee Aggregator 1.0.0。每个执行日都能看到[已有 LINK 直接转账](https://etherscan.io/tx/0x70cbebb2dd941e2f1711bbe3125bf82922d3db68f549f43d9acf1f0e9e4ca2fb)，排除在采购支出之外。
- [0x8f3b…bc70](https://etherscan.io/address/0x8f3b89e0a78d16eab1493cc8bbc6f6f33339bc70) 返回 GPV2CompatibleAuction v1.0.0。核对[同一笔交易中付出的 USDC 和收到的 LINK](https://etherscan.io/tx/0x0a39020d31850b4457e73b1ae643486fcfd8d329d84b29557b4b750c896ffc66)，再核对[买入批次转账](https://etherscan.io/tx/0x7ac4d47171b98178a05d783d82f3b6374dace004751ec825f95f657ff5d195dd)。
- [0x5680…171d](https://etherscan.io/address/0x5680681ed3767b96914ce741a308155c7fb9171d) 返回 Reserves 1.0.0。其收款后再向[战略储备转账](https://etherscan.io/tx/0x9e6317072a1fcc34115bf27bff462c59b38a9f2cf8cfd94be28110f1a44053ce)。该中转合约也有其他收款人，逐批核对本路径的到账和指定储备入账。四批分别相差不到 0.000000001 LINK，适用于这条已核路径。

## 复算

在同一目录运行 `python3 verify_link.py` 即可离线重放。脚本按请求体精确匹配归档，校验响应 SHA-256、交易回执和日期边界，再重算 CSV 与汇总 JSON。若需重新从节点获取，在空目录复制脚本并加 `--fetch`。重抓会产生新的抓取时间和文件哈希。

- 在以太坊主网按 UTC 午夜定位第一个区块，扫描 26452578 至 26667860，分段上限 1500 个区块。额外扫描两侧相邻各一天，排除 11 月 19 日的 31 笔交易，12 月 20 日没有该路径的采购。
- 检查竞拍合约全部 LINK 入账、LINK 和 USDC 出账、中转合约出账、战略储备全部 LINK 入账。同一 LINK 入库日志在两次独立扫描中比对后只保留一次。以交易哈希与日志索引为唯一键，在同笔交易内汇总同一对手方的付款与收币。只计有配对且收据成功的交易，排除四笔结余退回的各 0.000001 USDC，核对支付交易无 USDC 回流。一笔交易可含多组付款和收币，因此按交易数统计。
- `link-purchases.csv` 一笔采购一行。UTC 为实际执行时间，usdc_raw 和 link_raw 为最小单位整数，分别除以 10 的 6 次方和 10 的 18 次方。末两列为对应日志索引，多值用竖线分隔。`link-executions.json` 另列直接到账、中转及入储备的交易。
- `link-ethereum.jsonl.gz` 含 605 个公共 RPC 响应，保存节点 URL、请求体、真实抓取时间、响应原文和 SHA-256。抓取于 2026-12-21 18:17:32 至 18:23:07 UTC。此核对覆盖指定 30 天内上述以太坊路径，其他窗口需另行回放。

## 文件 SHA-256

```
215e3689ba46ce9b6369daad422da9aefe7da863bb191da9b7221d34b8841dc8  link-ethereum.jsonl.gz
ad864adeefe10f1caf62fc95e80e012dfcadbb3859a836e4c4b34a55faf52ba8  link-executions.json
c2d0938e7d6bf5587a8545a4cacc7f48eae404d5f5ad9e382d79bd1bfbdf39b5  link-purchases.csv
2b86eac05137764fa0b0387e6a8a6acea2ad6d69c4913825fd5012f6351f0a06  verify_link.py
```
