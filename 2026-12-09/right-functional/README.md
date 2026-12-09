# 右轮架空功能验证

试验日期为 2026-12-09。右轮使用 PCB1.4 Product 固件 2.0.1-dev-pcb1.4（ed4f8ba）、前馈＋PI 和固定 GMR 测速窗口。测试前后的控制配置读回一致。

| 试验 | 记录与结果 |
| --- | --- |
| ±10 rpm，各运行 1 秒 | [正转](forward/summary.json)与[反转](reverse/summary.json)均按预期方向运动，峰值分别为 17.349 和 17.674 rpm。 |
| 转动中收到双向速度零目标 | [片内记录](coast-trace/summary.json)显示 0.156 ms 后 PWM 归零，H 桥进入 COAST。 |
| 转动中普通 STOP | [结果](stop-moving/summary.json)显示从 CAN 帧起始到 PWM 归零为 0.156 ms。[首次试次](stop/summary.json)发出 STOP 时尚未起转。 |
| 转动中急停 | [结果](estop/summary.json)显示 PWM 在 0.140 ms 内归零，普通 STOP 后急停仍锁存。 |
| 续期超时 | [片内记录](lease-trace/summary.json)显示从最后一帧有效目标到 PWM 归零为 299.200 ms，节点报告故障 2。 |
| 相对定位 36° | [结果](position/summary.json)显示最终位移 36.200°。 |

每个试次的 feedback.jsonl 包含连续 CAN 反馈。outputMilliRpm 是节点的 MT 输出轴测速，motorMilliRpm 是 GMR 电机轴测速，positionCount 是输出轴累计计数，每圈 32768 个计数，sampleUs 是节点采样时钟。停车时序基于节点内部时间戳，现场尚无物理断开 CAN 或引脚级同步采集结果。

[试验前参数](right-A-pre.json) · [试验后参数](right-A-post.json)
