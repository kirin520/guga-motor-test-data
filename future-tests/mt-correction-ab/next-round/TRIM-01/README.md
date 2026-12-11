# 右轮 MT 慢修正 C 对照试验

> **2026-12-11 当前开发路线：**[先解决起动失败与运行波动，验收空载可用模式](../NO_LOAD_ACCEPTANCE_PLAN.md)。C 已实现并完成本页对照，但未显示一致收益，当前保留为试验选项。空载默认候选采用前馈＋GMR PI＋改进 S，旧 MT 慢修正与 C 关闭，MT 测量和起动确认保留。

2026-12-10，PCB1.4 右轮架空。每对试次使用同一固件版本、起动方式和速度控制参数，运行前切换 MT OFF 或 C。供电电压未测。

| Product | 试验 | 有效试次 | 分析 | 原始数据与复算 |
| --- | --- | ---: | --- | --- |
| 2.0.11 | 正反向 10→20→10 rpm | 4 | [积分冻结分析](BENCH_REPORT_211.md) | [原始数据](campaign-211/captures/) · [低速复算](campaign-211/summary-first-pairs-retry.json) |
| 2.0.12 | 正反向 10→20→10 rpm | 4 | [修正后的对照分析](BENCH_REPORT_212.md#102010-rpm) | [原始数据](campaign-212/captures/) · [低速复算](campaign-212/summary-low.json) |
| 2.0.12 | 静止起步至 60 rpm，60→80→60 rpm 试跑及正反向 60→100→60 rpm 对照 | 5 | [高速对照分析](BENCH_REPORT_212.md#正反向静止起步与-6010060-rpm) | [原始数据](campaign-212-high/captures/) · [80 rpm 试跑复算](campaign-212-high/summary-pilot.json) · [100 rpm 对照复算](campaign-212-high/summary-high.json) |

2.0.11 的首条采集在发出运动指令前因主机记录字段缺失而中止，原记录单独保留，有效对照共四条。2.0.12 的高速复算同时包含一条 80 rpm 试跑和四条 100 rpm 正式对照。 [2.0.11 首次采集记录](campaign-211/captures/trim-c-001/trial.json)

每条试次的 `uart.jsonl` 为原始串口报文，`feedback.jsonl` 为解码后的反馈，`startup-diagnostics.json` 为轮端控制诊断，`trial.json` 记录工况、命令时间和参数恢复。固件清单记录构建标识与哈希。归档文本使用 LF 行尾。

[2.0.11 控制逻辑回放](arm-replay-results.json) · [2.0.12 积分冻结回放](arm-212-ramp-hold-results.json) · [2.0.12 兼容性回放](arm-212-compatibility-results.json) · [高速指令回放](arm-212-high-profiles.json) · [文件 SHA-256](SHA256SUMS)
