# PCB1.4 右轮空载试验，Product 2.0.13 至 2.0.21

> **下一步执行（2026-12-12）：**[标准运行模式定版与工程精简](../STANDARD_MODE_ENGINEERING_PLAN.md)。接受最新芯片校准后的右轮空载性能，固定标准配置，整理并精简工程，短回归后推进左轮和双轮。本批历史判定与原始结果保持不变；反向八阶及原收稳差距保留为已知问题，不再阻塞工程整理。

2026-12-11，右轮节点 1 架空，母线电压未测。**反向高速的平均轮速接近目标，但波动和收稳时间仍超限。** 在 2.0.20 的反向 −100 rpm 对照中，关闭旧 MT 角度表后，轮速偏离指令超过 1 rpm 的时间占比从 12.34% 降至 5.11%，仍超过 5% 上限。每圈八次的位置波动幅值从 0.09201° 变为 0.09151°。区分真实传动波动与 MT 测角误差仍需同轴独立测量。 [反向高速波动专题](REVERSE_HIGH_SPEED.md) · [空载验收计划](../NO_LOAD_ACCEPTANCE_PLAN.md)

![反向高速开关角度表前后的带外时间与八阶位置幅值](measurement/reverse-high-speed.png)

## 实测和复算

本轮有 42 条实机记录，包括 27 条起动、2 条双轴同拍采集、12 条速度阶跃和 1 条单独关闭角度表的对照。38 条完成采集，4 条因起动故障中断。42 条记录的 69,912 帧轮端反馈均已与原始 UART 报文逐帧核对。采集完成的试次也保留了超限结果。

| Product 与固件清单 | 固件提交 | 实测记录 | 原始采集与分析 |
| --- | --- | --- | --- |
| [2.0.13](firmware/2.0.13.json) | `f012aef` | 起动 5 条，含 1 条中断。正反 60 rpm 同拍各 1 条 | [起动数据](campaign-213/captures/) · [起动分析](STARTUP_REPORT_213.md) · [同拍计数](measurement/paired/) · [双轴复算](measurement/MEASUREMENT_REPORT.md) |
| [2.0.14](firmware/2.0.14.json) | `749527a` | 起动 2 条，含 1 条中断 | [原始数据](campaign-214/captures/) · [逐条结果](campaign-214/summary-through-fault.json) |
| [2.0.15](firmware/2.0.15.json) | `ddc65f4` | 起动 2 条 | [原始数据](campaign-215/captures/) · [逐条结果](campaign-215/summary-pair.json) |
| [2.0.16](firmware/2.0.16.json) | `dac214e` | 起动 2 条，含 1 条中断 | [原始数据](campaign-216/captures/) · [逐条结果](campaign-216/summary-through-fault.json) |
| [2.0.17](firmware/2.0.17.json) | `8e5580d` | 仅构建与离线回放，实测 0 条 | [48 组升速命令回放](arm/profile-sweep-217.json) · [起动与再起动回放](arm/candidate-replay-217.json) |
| [2.0.18](firmware/2.0.18.json) | `83acc25` | 反向起动 1 条，故障中断 | [原始数据](campaign-218/captures/) · [中断记录](campaign-218/summary-through-fault.json) · [历次失速分析](STARTUP_FINDINGS.md) |
| [2.0.19](firmware/2.0.19.json) | `af01e9d` | 起动 11 条，反向高速阶跃 4 条 | [起动数据](campaign-219/captures/) · [起动报告](STARTUP_REPORT_219.md) · [阶跃数据](decel/campaign-219/captures/) · [反向高速分析](measurement/MEASUREMENT_219.md) |
| [2.0.20](firmware/2.0.20.json) | `29e84bd` | 正反向高速、低速阶跃共 8 条，反向关表 1 条 | [阶跃数据](decel/campaign-220/captures/) · [关表数据](decel/mt-raw-220/captures/mt-raw-001/) · [关表对照复算](decel/mt-raw-220/summary.json) · [高速平台分析](measurement/MEASUREMENT_220.md) |
| [2.0.21](firmware/2.0.21.json) | `fa4260b` | 低速起动 4 条 | [原始数据](bench/campaign-221/captures/) · [起动报告](STARTUP_REPORT_221.md) · [实测输入回放](arm/measured-221.json) |

## 如何解读结果

- **起动。** 2.0.19 的 11 条记录均通过预设筛查，其中一条 +15 rpm 在持续起转前有约 60 ms 的短暂停顿。2.0.20 的两条 +10 rpm 起动峰值为 12.065 和 12.418 rpm。2.0.21 的四条起动均通过，只有 +15 rpm 触发快速撤出。该版本尚无高速平台实测。 [2.0.20 起动复核](decel/STARTUP_CHECK_220.md) · [2.0.21 逐条结果](bench/campaign-221/summary.json)
- **调速。** 2.0.19 的两档减速斜坡均增加了首秒误差积分。2.0.20 将减速比例设定值权重设为 0.75 后，四组下冲都减小，但正向高速升速超调比同组原 PI 高 29.4%。升速发生在第一次减速前，单对记录不足以将超调差异归因于减速加权。 [减速报告](decel/DECELERATION_REPORT.md) · [局部模型估计](arm/N2_LOCAL_MODEL_219.md) · [四对阶跃结果](decel/campaign-220/summary.json)
- **测速。** 旧 MT 慢修正和 C 在上述高速试验中均关闭。角度表单独调整输出轴测速。2.0.20 反向关表试次只将 RAM 参数 `0x0402` 从 1 改为 0，停机后恢复。实机关表与在同一条轨迹上离线去表分别统计。 [开表原始数据](decel/campaign-220/captures/decel-002/) · [关表读回](decel/mt-raw-220/parameter-restoration/) · [反向专题](REVERSE_HIGH_SPEED.md)

## 原始记录与文件校验

每次实测以 `trial.json` 标识，`uart.jsonl` 保存主控串口原文，`feedback.jsonl` 保存解码后的轮端反馈。`startup-diagnostics.json` 记录起动或变速触发的控制分项，`paired-counts.jsonl` 保存同拍双轴计数。中断试次保留 `runner-interruption.json`、停机前的 52 拍诊断和故障读回。各批次的 `execution/` 保存定角、控制选择及参数恢复记录。

固件清单中的提交和文件名对应固件工程，`post-program-*` 保存烧录后的参数读回。计划中的待测试项、历史输入复算和 ARM 回放均不计入实机次数。原始 JSON、JSONL 和参数串口记录保留采集时的字节及行尾。在本目录执行 `sha256sum -c SHA256SUMS` 可核对文件。 [文件校验清单](SHA256SUMS)
