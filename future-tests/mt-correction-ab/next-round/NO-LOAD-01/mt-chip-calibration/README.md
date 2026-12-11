# 右轮 MT6826S 芯片自校准前后对照

**芯片自校准完成，反向每圈八次的波动仍然明显。** 在 −100 rpm 下，双轴角度差的二阶幅值下降 80.4%，八阶幅值只下降 10.2%。校准后的八阶幅值约为正向的 13.5 倍。反向轮速超出目标 ±1 rpm 的时间占比从 6.42% 降到 5.44%，仍高于 5% 上限。

**原软件角度表会放大校准后的低阶测速波动。** 对校准后的同一条 −100 rpm 记录做 50 ms 窗口离线回放，套用原表后轮速标准差由 0.5792 增至 0.8035 rpm，八阶速度幅值几乎相同。六个速度段均观察到标准差增加。

![左图比较芯片校准前后的双轴角度差，右图比较校准后反向同一轨迹在关闭和叠加原软件表时的速度幅值](mt-chip-orders.png)

## 实测范围与原始数据

2026 年 12 月 11 日，PCB1.4 右轮节点 1，车架固定、两轮架空。芯片自校准前后，正反向各测一条 60 → 100 → 60 rpm 轨迹，每段分别持续至少 12、13、13 秒。四条记录均关闭节点软件角度表（`0x0402=0`）、MT 慢修正和周期 PWM 学习，使用同一 Product 2.0.22 镜像（源码 `c448e53`）、固定窗口 GMR 速度反馈、前馈加 PI、正向 75‰ 和反向 70‰ 起动策略，以及 0.75 的减速比例权重。未记录母线电压和温度。每种条件各一次，结果适用于这组空载记录。[固件信息](../mt-calibration-next/firmware.json) · [试验设置](after/plan.json)

| 芯片状态 | 试次 | 串口原文 | CAN 反馈 | SWD 原始记录 | 同一控制周期的双轴及 PI 数据 |
| --- | --- | --- | ---: | ---: | --- |
| 校准前 | [反向](../mt-calibration-next/captures/raw-reverse/) | [UART](../mt-calibration-next/captures/raw-reverse/uart.jsonl) | [3,946 帧](../mt-calibration-next/captures/raw-reverse/feedback.jsonl) | [7,617 条](../mt-calibration-next/captures/raw-reverse/swd/stream.jsonl) | [解码记录](../mt-calibration-next/captures/raw-reverse/control-sync.jsonl) |
| 校准前 | [正向](../mt-calibration-next/captures/raw-forward/) | [UART](../mt-calibration-next/captures/raw-forward/uart.jsonl) | [3,947 帧](../mt-calibration-next/captures/raw-forward/feedback.jsonl) | [7,613 条](../mt-calibration-next/captures/raw-forward/swd/stream.jsonl) | [解码记录](../mt-calibration-next/captures/raw-forward/control-sync.jsonl) |
| 校准后 | [反向](after/raw-reverse/) | [UART](after/raw-reverse/uart.jsonl) | [3,947 帧](after/raw-reverse/feedback.jsonl) | [7,617 条](after/raw-reverse/swd/stream.jsonl) | [解码记录](after/raw-reverse/control-sync.jsonl) |
| 校准后 | [正向](after/raw-forward/) | [UART](after/raw-forward/uart.jsonl) | [3,939 帧](after/raw-forward/feedback.jsonl) | [7,614 条](after/raw-forward/swd/stream.jsonl) | [解码记录](after/raw-forward/control-sync.jsonl) |

校准前两条记录来自 MT-CAL-01 的关表试次。该批次另有软件表训练、原表和候选表试次。本次芯片前后比较仅选取上表四条记录，分析时分别使用各自上电后的 MT 零点。两个方向的运动前快照均只有 `0x0705` 从 8,950 变为 1,742 计数，其余 127 项参数一致。[校准前软件表试验](../mt-calibration-next/) · [校准前汇总](before-summary.json) · [校准后汇总](after/summary.json)

## 反向八阶波动

将 GMR 电机轴角度按 28.24735 的减速比折算到输出轴，用 MT 输出轴角度减去折算值。取各速度段最后 10 秒约 200 Hz 的同步计数，以 MT 原生单圈角为相位参考，按实际采样间隔加权，同时拟合线性趋势和一、二、七、八、九阶正弦及余弦项。表中幅值为单边峰值。八阶表示输出轴每圈重复八次，60 rpm 时对应 8 Hz，100 rpm 时约为 13.33 Hz。

| 双轴角度差 | 校准前 | 校准后 |
| --- | ---: | ---: |
| −100 rpm 一阶 | 0.09569° | 0.06359° |
| −100 rpm 二阶 | 0.06598° | 0.01294° |
| −100 rpm 八阶 | 0.10155° | 0.09120° |
| +100 rpm 八阶 | 0.00492° | 0.00675° |
| 起动至 −60 rpm 八阶 | 0.09990° | 0.09013° |
| 回落至 −60 rpm 八阶 | 0.09771° | 0.08952° |

在每个校准状态内，先将正反向八阶余弦系数相减，再将正弦系数相减，对两项差值求平方和的平方根。这个量同时考虑幅值与相位。100 rpm 时正反向八阶矢量差由 **0.09665° 变为 0.09707°**。校准后 −100 rpm 的 15 个完整转次中，八阶相位集中度为 0.996（1 表示各圈相位完全一致），正向为 0.548。反向波动反复出现在接近的轴角位置。[各段一、二、八阶及正反向矢量差](order-comparison.json)

校准后 −100 rpm 的同一时段内，以固定 50 ms 窗口复算，MT 轮速八阶峰值为 0.53055 rpm，GMR 折算轮速为 0.00204 rpm，实际施加的 PWM 八阶峰值为 0.0108‰。电机轴和 PWM 中均未观察到与输出端相当的方向差异。GMR 位于减速器前端，现有记录仍无法区分输出轴真实运动与 MT 测角误差。可在同一输出轴上同步采集独立角度参考，检查该参考是否也出现相同的反向八阶幅值和相位。

## 原软件角度补偿

原表按一阶正弦、一阶余弦、二阶正弦、二阶余弦排列，系数为 `[163, 20, 17, -177]` 毫度。将这组系数应用于已校准的 MT 原始计数，按相同的 50 ms 窗口离线计算两组轮速。每一行的两列结果都来自同一条运动记录，控制输出和机械轨迹相同。校准后车轮实测时软件表始终关闭。

| 速度段 | 关表标准差 (rpm) | 叠加原表标准差 (rpm) | 关表带外时间占比 | 叠加原表带外时间占比 |
| --- | ---: | ---: | ---: | ---: |
| 起动至 −60 | 0.5737 | 0.6683 | 8.39% | 13.92% |
| 加速至 −100 | 0.5792 | 0.8035 | 8.56% | 22.75% |
| 回落至 −60 | 0.5761 | 0.6732 | 8.71% | 15.03% |
| 起动至 +60 | 0.4083 | 0.5022 | 0.93% | 4.46% |
| 加速至 +100 | 0.4209 | 0.6285 | 1.65% | 11.12% |
| 回落至 +60 | 0.4069 | 0.5063 | 1.28% | 4.66% |

在 −100 rpm 的回放中，叠加原表后，一阶速度幅值从 0.17654 增至 0.45953 rpm，二阶从 0.10318 增至 0.66590 rpm，八阶从 0.53055 变为 0.53081 rpm。**原表放大的主要是一、二阶，关表后反向八阶仍然存在。** 这组离线对照支持后续排查先关闭原表。如果需要软件补偿，应使用芯片校准后的新记录重新拟合，并在独立试次上验证。[原表系数与试跑开关](after/raw-reverse/mt-readback.json) · [回放明细](after/summary.json)

## 实测轮速与收稳时间

实测指标取节点通过 CAN 上报的轮速。按各段末 10 秒内的实际采样时间加权，带外时间占比指轮速超出目标 ±1 rpm 的时间比例，上限为 5%。60 和 100 rpm 的标准差上限分别为 0.50 和 0.60 rpm。收稳要求为从节点接受目标起 2 秒内开始出现连续 500 ms 的带内记录。表中箭头左侧为芯片校准前，右侧为校准后。

| 速度段 | 校准后均速 (rpm) | 标准差 (rpm) | 带外时间占比 | 校准后首次连续 500 ms 入带的起点 |
| --- | ---: | ---: | ---: | ---: |
| 起动至 −60 | −60.019 | 0.561 → 0.516 | 7.06% → 4.44% | 3.994 s |
| 加速至 −100 | −100.009 | 0.547 → 0.523 | 6.42% → 5.44% | 未出现，最长约 460 ms |
| 回落至 −60 | −60.007 | 0.549 → 0.526 | 6.07% → 4.95% | 5.040 s |
| 起动至 +60 | +60.009 | 0.378 → 0.348 | 0.49% → 0.12% | 1.507 s |
| 加速至 +100 | +100.021 | 0.422 → 0.399 | 1.11% → 1.02% | 1.050 s |
| 回落至 +60 | +60.005 | 0.374 → 0.363 | 0.67% → 0.45% | 0.815 s |

正向三段均通过。反向两段 −60 rpm 的标准差仍超限，−100 rpm 带外时间仍超限，三段均未在规定时间内收稳。校准后从接受阶跃指令到完成速度变化量的 90%，反向加速和减速分别用时 109.6 和 129.6 ms，正向分别用时 109.9 和 124.7 ms。反向减速下冲 3.27 rpm，正向下冲 3.21 rpm。两方向的阶跃响应时间和下冲均符合要求。[实测响应及各项判定](after/results.json)

## 自校准记录与停机读回

右轮节点收到一次任务 4 的启动指令。电机轴目标为 1,850 rpm，折算为输出轴约 65.5 rpm。上位机在发起任务后 19.369 s 首次读到完成状态，校准结果为 3，错误码为 0，芯片要求断电。发送停车命令后，操作员将右轮驱动板断电再上电。复查时校准状态、错误码和断电要求均为 0，传感器自检结果为 7。校准过程单独记录，共收 2,062 帧，其中 110 帧时间戳重复，保留 1,952 个不同时间戳的反馈样本。这些样本不参与高速对照。[校准任务](calibration/execute-122954-813430/result.json) · [串口原文](calibration/execute-122954-813430/uart.jsonl) · [校准过程反馈](calibration/execute-122954-813430/feedback.jsonl) · [上电复查](calibration/verify-123043-929056/before.json) · [静态自检](calibration/verify-123043-929056/static.json)

校准后两条高速试次共 7,886 帧 CAN 反馈、15,231 条控制记录。两次采集均无丢样、调度超时或编码器失效。每个方向的 36 条起动诊断和 142 条减速诊断均通过同步核对。停车后节点已恢复试跑前的原软件角度表、MT 慢修正和周期 PWM 学习。重新读回的 128 项参数与本次重新上电后试跑前一致，节点参数 Flash 序号为 11。主控待机，左右轮目标、反馈速度和故障码均为 0。[反向核查](after/raw-reverse/sync-check.json) · [正向核查](after/raw-forward/sync-check.json) · [参数读回](finished/final-export.json) · [最终状态](finished/stationary-end.jsonl)

## 离线复算

保留相邻的 `mt-calibration-next` 和 `mt-chip-calibration` 两个目录。在本目录使用 Python 3.10 以上及 NumPy 运行以下命令。两份报告均使用 NumPy 2.5.5 生成。[复算程序](../mt-calibration-next/analyze_mt_trials.py) · [校准前文件校验清单](../mt-calibration-next/SHA256SUMS) · [本轮文件校验清单](SHA256SUMS)

```powershell
python ../mt-calibration-next/analyze_mt_trials.py --old 163 20 17 -177 --trial RAW ../mt-calibration-next/captures/raw-reverse --trial RAW ../mt-calibration-next/captures/raw-forward --output recomputed-before.json
python ../mt-calibration-next/analyze_mt_trials.py --old 163 20 17 -177 --trial RAW after/raw-reverse --trial RAW after/raw-forward --output recomputed-after.json
```

每个试次在 `trials` 中按 `initial`、`upper`、`return` 划分三个速度段。实测轮速取 `platforms.<段>.speedMetrics.MT_CAN`。双轴角度差取 `synchronousControl.platforms.<段>.positionDeg.MT_RAW_MINUS_GMR.order`，同一阶次的正反向复系数差的模为 `vectorDifferenceDeg`。软件表回放取 `synchronousControl.platforms.<段>.velocityRpm` 下的 `RAW50` 和 `OLD50`。顶层 `comparison.fixed50` 从约 100 Hz 的 CAN 位置复算，文中软件表回放使用约 200 Hz 的同步计数。
