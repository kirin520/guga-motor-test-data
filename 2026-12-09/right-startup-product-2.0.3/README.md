# 右轮 Product 2.0.3 起动标定与前馈验证

2026-12-09 在固定架空车架上测 PCB1.4 右轮节点 1。固件为 Product `2.0.3-dev-pcb1.4`，源码提交 `848f3030100c42b2f251028cafac56776381d644`。共取得 4 条完整闭环起动试次和 55 条开环采集。闭环使用前馈＋PI、固定 GMR 测速和开启的 MT 慢修正。供电电压和电机温度未记录。[汇总数据](bench-summary.json) · [程序读回](right-program-verification.json)

## 起转与维持占空比

静止起转使用 350 ms 固定 PWM。起转通过要求 GMR 和 MT 至少连续 4 个采样间隔同向推进，MT 累计位移至少 46 个原始计数，并在软件首次施加 PWM 后 200 ms 内确认。每个角度的同档合格配对实际角差不超过 2°。

| MT 原始起动角 | 正向最低合格档 | 反向最低合格档幅值 |
| --- | ---: | ---: |
| 约 0° | 65‰ | 65‰ |
| 约 90° | 65‰ | 65‰ |
| 约 180° | 70‰ | 70‰ |

正向 +70‰ 在约 90° 的独立复验中有一次未起转。提高到 **+75‰** 后，在约 0°、90°、180° 共做 4 次，均在 **95～116 ms** 内确认起转。反向 **−70‰** 在约 90° 和 180° 的两次独立复验中均通过，确认时间为 **96～116 ms**。筛选和独立复验分别保留，便于检查同档偶发的未起转情况。[分角度筛选](startup-calibration/startup-calibration-summary.json) · [独立复验](maintenance-calibration/refined-summary.json)

维持输出从已经转动的同方向平台降档测得。正向 +53‰ 维持 10.25 rpm，反向 −55～−56‰ 维持 9.92～10.15 rpm。正向 +80‰ 约为 20.23～20.51 rpm，反向 −82‰ 约为 19.96 rpm。正向 +48‰ 一次维持 8.60 rpm，另一次未形成有效平台。反向 −54‰ 在两条试次中均未形成有效平台。低档固定 PWM 未得到可重复的约 5 rpm 稳定平台。[正向降档](maintenance-calibration/forward-lower-hold/result.json) · [反向降档](maintenance-calibration/reverse-hold-boundary/result.json) · [全部维持平台](maintenance-calibration/refined-summary.json)

## 10 rpm 前馈候选对照

先用原设置测正反各一条。候选试次只在 RAM 调整前馈，正向增益 `0x0406` 从 `6721` 调到 `7393`（Q16），正向偏置 `0x0407` 从 25 调到 24‰，反向偏置 `0x080D` 从 26 调到 30‰。原参数与候选的 MT 起动角差分别为正向 **1.154°**、反向 **0.220°**。反向候选第一次在串口状态检查时中断，未发出运动指令，表中使用复测。[候选参数](maintenance-calibration/feedforward-candidate-refined.json) · [中断记录](maintenance-calibration/candidate-reverse/trial.json)

| 指标 | 正向原参数 | 正向候选 | 反向原参数 | 反向候选 |
| --- | ---: | ---: | ---: | ---: |
| START 收帧到首次非零 PWM 写入，ms | 58.700 | 56.664 | 58.352 | 58.645 |
| 首次施加 PWM 到持续起转，ms | 654.008 | 49.071 | 40.188 | 80.074 |
| MT 起动峰值，rpm | 22.543 | 13.267 | 12.312 | 12.993 |
| 起动前 2 s 绝对速度误差积分，rpm·s | 12.692 | 2.970 | 3.177 | 3.443 |

正向候选在本次配对中同时缩短了起动等待、降低了峰值。反向提高前馈偏置后，起动等待和峰值均增加。每方向只有一对有效闭环试次，输出轴角度配对无法控制电机转子相位，结果用于筛选复验对象。[闭环逐次数据](bench-summary.json)

试验结束后恢复原 RAM 参数。控制开关、模型、参数和 Flash 保存序号 11 均已读回核对。两轮转速为 0 rpm，故障码为零。[恢复后参数](parameters-after-candidate-final-restore.json) · [最终停车状态](stationary-final.json)

## 下一步：处理 START → PWM 的等待

本轮精确时间戳把等待拆分为：`targetAccept→START_rx` 约 30～56 ms；`START_rx→runAuthorized` 约 0.18 ms；**`runAuthorized→bridgePrepare` 约 56～59 ms**；`bridgePrepare→firstPwmWrite` 约 0.014 ms。`firstPwmWrite→firstPwmApplied` 约 4.7～5.0 ms，仍需核对 `applied` 事件是否为软件下一控制拍而非物理 PWM 引脚。

已将首要代码排查点写入[本机 Codex 修复任务书](../../future-tests/mt-correction-ab/CODEX_STARTUP_LATENCY_TASK.md)，并纳入[下一轮实验计划 LATENCY-01](../../future-tests/mt-correction-ab/NEXT_EXPERIMENT_PROTOCOL.md)。此项**尚未完成固件修复或上板复验**。

## 原始记录与时间定义

- 四个完整闭环目录均有 `trial.json`、参数快照、`feedback.jsonl`、`startup-diagnostics.json` 和 `measurement-summary.json`。合计 2,480 条轮端反馈和 568 行控制分项。每条记录包含 10 个起动事件和 142 行控制分项。起动日志前 100 行按约 5 ms 采样，余下 42 行间隔至少 50 ms。[原参数正向](meas-forward/) · [原参数反向](meas-reverse/) · [候选正向](maintenance-calibration/candidate-forward/) · [候选反向](maintenance-calibration/candidate-reverse-retry-02/)
- 诊断时刻共用节点微秒时钟。`firstPwmWriteUs` 为第一次非零 PWM 比较寄存器的软件写入时刻，`firstPwmAppliedUs` 为节点记录的首次施加时刻。持续起转使用同向 MT 转速达到 0.8 rpm 且保持至少 90 ms 的区间起点。首 2 s 误差积分以首次施加 PWM 为起点，使用范围内轮端样本的实际时间间隔计算。
- 55 条有效开环采集共 2,328 个节点原始样本，其中 47 条用于静止起转，8 条用于维持输出。每条包含 `raw-capture.json`、`feedback.jsonl`、摆角和计算结果。原始记录逐段保留实际施加占空比和相对采集起点的时间戳。维持转速用平台末 400 ms 至末 40 ms 的有效样本复算，并检查双轴方向和速度稳定性。一次已完成的正向 +70‰ 采集在停稳后补读。[起转数据目录](startup-calibration/) · [维持与候选数据目录](maintenance-calibration/)
