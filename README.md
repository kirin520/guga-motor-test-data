# Guga 电机节点实测数据

这里记录 PCB1.4 电机节点的台架和整车试验。每组数据附固件版本、试验条件、参数快照和测量方法，便于复算并引用同一批试次。

| 日期 | 试验 | 数据 |
| --- | --- | --- |
| 2026-12-09 | 右轮架空功能验证 | [正反转、滑行、制动、急停、续期超时与短距离定位](2026-12-09/right-functional/) |
| 2026-12-09 | 右轮架空速度试验 | [10 rpm 重复起动与转动中的 10 → 20 → 10 rpm 阶跃](2026-12-09/right-startup-speed-steps/) |
| 2026-12-09 | 右轮 MT 慢修正 A/B 试跑 | [四条有效试次、初步分析和改进方向](future-tests/mt-correction-ab/2026-12-09-pilot/) |
| 2026-12-09 | 右轮 MT 慢修正正式对照 | [八条正式试次、角度配对、复算结果和原始数据](future-tests/mt-correction-ab/2026-12-09-complete/) |
| 2026-12-09 | 右轮 Product 2.0.3 起动标定与前馈验证 | [起动事件、起转与维持占空比、前馈候选对照](2026-12-09/right-startup-product-2.0.3/) |
| 2026-12-10 | 右轮 Product 2.0.4 前馈重复性试验 | [FFW-01 的 18 对分析、36 条原始采集及参数读回](future-tests/mt-correction-ab/next-round/FFW-01/) |
| 2026-12-10 | 右轮 Product 2.0.5 独立起动策略 | [START-02 的 4 条试跑、27 条正式对照及双轴和 PI 交接分析](future-tests/mt-correction-ab/next-round/START-02/) |
| 2026-12-10 | 右轮正向 +10 rpm 起动筛查 | [START-03 的十二个起始角、原始采集和逐条分析](future-tests/mt-correction-ab/next-round/START-03/) |
| 2026-12-10 | 右轮反向 −10 rpm 起动对照 | [START-04 的前馈＋PI 与 −70‰ 起动策略对照、原始采集和逐条分析](future-tests/mt-correction-ab/next-round/START-04/) |
| 2026-12-10 | 右轮 Product 2.0.7 起动筛查 | [180° 反向复测及 START-05 的 ±10、±20 rpm 报告](future-tests/mt-correction-ab/next-round/START-05/) |
| 2026-12-10 | 右轮 Product 2.0.9 反向起动复测 | [181.011° 单点 S70 原始数据、100 ms 推进确认及对照分析](future-tests/mt-correction-ab/next-round/START-05/product-2.0.9/) |
| 2026-12-10 | 右轮 Product 2.0.10 起动策略 S | [±10.5、±15 rpm 静止起动、反向换角复测和同会话零速再起动](future-tests/mt-correction-ab/next-round/START-05/product-2.0.10/) |
| 2026-12-10 | 右轮 Product 2.0.11／2.0.12 MT 慢修正 C | [正反向 10→20→10 rpm、60 rpm 起步和 60→100→60 rpm 对照](future-tests/mt-correction-ab/next-round/TRIM-01/) |
| 2026-12-11 | 右轮 Product 2.0.13 至 2.0.21 空载试验 | [42 条原始记录、起动和减速分析](future-tests/mt-correction-ab/next-round/NO-LOAD-01/) · [反向高速波动专题](future-tests/mt-correction-ab/next-round/NO-LOAD-01/REVERSE_HIGH_SPEED.md) |
| 2026-12-11 | 右轮 Product 2.0.22 软件角度表校准 | [MT-CAL-01 双向训练、五条实测对照及停机读数](future-tests/mt-correction-ab/next-round/NO-LOAD-01/mt-calibration-next/) |
| 2026-12-11 | 右轮 MT6826S 芯片自校准 | [校准过程、断电复查、正反向原始数据及反向八阶分析](future-tests/mt-correction-ab/next-round/NO-LOAD-01/mt-chip-calibration/) |
| 2026-12-12 | 右轮 Product 2.0.24 空载试验 | [四条实测与反向高速八阶分析](future-tests/mt-correction-ab/next-round/engineering-consolidation/product-2.0.24/) · [100 rpm 剩余波动频谱](future-tests/mt-correction-ab/next-round/engineering-consolidation/product-2.0.24/residual-spectrum.png) · [原始数据](future-tests/mt-correction-ab/next-round/engineering-consolidation/product-2.0.24/captures/) |

## 分析报告与后续计划

- **[Product 2.0.24 右轮实测与高速波动](future-tests/mt-correction-ab/next-round/engineering-consolidation/product-2.0.24/)**　分段交叉验证中，离线扣除八阶分量后，反向两段 60 rpm 的轮速方差分别下降 49.2% 和 47.1%，−100 rpm 仅下降 23.4%。正反向 100 rpm 均未连续 500 ms 保持在目标 ±1 rpm 内，剩余波动在约 4.36 Hz 和 45.41 Hz 均有峰值。
- **[当前开发任务：标准运行模式定版与工程精简](future-tests/mt-correction-ab/next-round/STANDARD_MODE_ENGINEERING_PLAN.md)**　2026-12-12：接受现有右轮空载性能，固定前馈＋GMR PI＋S＋N2，统一上电配置，裁剪诊断与实验资源，完成短回归后推进左轮、双轮联调和整车落地。反向八阶及原收稳指标差距保留为已知问题，不再阻塞工程整理。
- **[MT6826S 芯片自校准前后对照](future-tests/mt-correction-ab/next-round/NO-LOAD-01/mt-chip-calibration/)**　校准后 −100 rpm 的双轴角度差八阶幅值为 0.09120°，约为正向的 13.5 倍。同一轨迹按 50 ms 窗口回放时，叠加原软件角度表使一、二阶速度波动增大。
- [历史计划：MT-CAL-01 试验与反向高速波动排查方法](future-tests/mt-correction-ab/next-round/NO-LOAD-01/MT_CALIBRATION_NEXT_PLAN.md)

- **[反向高速波动排查](future-tests/mt-correction-ab/next-round/NO-LOAD-01/REVERSE_HIGH_SPEED.md)**　右轮 −100 rpm 实测中，关闭旧 MT 角度表后，轮速超出目标 ±1 rpm 的时间占比从 12.34% 降至 5.11%，仍超过 5% 上限。每转八次的位置波动仍在。
- [历史空载开发计划与原验收指标](future-tests/mt-correction-ab/next-round/NO_LOAD_ACCEPTANCE_PLAN.md)
- [Product 2.0.7 之后的历史阶段计划：起动范围与 MT 慢修正 C](future-tests/mt-correction-ab/next-round/START-05/NEXT_DEVELOPMENT_PLAN.md)
- [右轮速度控制分析：数据复算、问题假设、MT 慢修正 A/B 及下一轮测试计划](2026-12-09/right-startup-speed-steps/CONTROL_ANALYSIS_AND_TEST_PLAN.md)
- [正式 8 条 MT 慢修正 A/B 数据独立复核与异常起动分析](future-tests/mt-correction-ab/2026-12-09-complete/CONTROL_ANALYSIS_REVIEW.md)
- [START-02 阶段结论与历史开发计划](future-tests/mt-correction-ab/next-round/START-02/NEXT_DEVELOPMENT_PLAN.md)
- [总体实验方法、当前状态与历史任务](future-tests/mt-correction-ab/NEXT_EXPERIMENT_PROTOCOL.md)
- [历史任务书：START→PWM 延迟排查及早期开发交接](future-tests/mt-correction-ab/CODEX_STARTUP_LATENCY_TASK.md)

右轮试验均使用架空的 PCB1.4 节点 1。闭环试次使用前馈＋PI 和固定 GMR 测速窗口。功能验证和重复起动试验使用 Product 2.0.1-dev-pcb1.4（`ed4f8ba`），MT 慢修正 A/B 使用 Product 2.0.2-dev-pcb1.4（`eb7935d`），起动标定和前馈验证使用 Product 2.0.3-dev-pcb1.4（`848f303`），FFW-01 使用 Product 2.0.4-dev-pcb1.4（`68fcc1e`），START-02 和 START-03 使用 Product 2.0.5-dev-pcb1.4（`b95d968`），START-04 三角筛查使用 Product 2.0.6-dev-pcb1.4（`d60fd9f`），180° 反向复测和 START-05 使用 Product 2.0.7-dev-pcb1.4（`05607df`）；后续反向确认使用 2.0.9（`c438c89`），起动范围与同会话再起动使用 2.0.10（`a0e4e9d`），TRIM-01 使用 2.0.11（`7f3463b`）及 2.0.12（`201f51b`）。供电电压未记录。
