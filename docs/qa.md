# 独立 QA 签署｜主机逻辑与现场原图复核

**签署范围：** QA 未改产品实现；测试走设置、会话、M5/M6、装配邮箱以及工作线程。时间均为可控的单调毫秒，声音断言指蜂鸣器命令，不是实物发声。真实工作线程的换框测试只替换传感器、识别器和时钟。QA 不签署 40/60 cm 拍屏、LCD/触摸效果、物理发声、独立上电、整板死机或 native 调用永久挂起时的响应保证。

## FIELD-MAP 签名

1. 用户两份图片哈希均与随附元数据相符；原图 1920×1080，圈注 1260×708。两者视角/范围不同，不能按分辨率比复制框。
2. 独立于 M2 候选，先按参考图红色圈线和布局定六个邻域，**在六个邻域以外**做背景特征配准，得到 539 对、409 内点，投影误差 P95 2.32 px。对照横罐左右液位标、相邻阀门与管线、两个右侧竖图形和对应行；用局部像素亮度的连通区而非 OCR 核对实际原图各行包络和邻近干扰。视觉后端限流，本次使用本机 OpenCV/Pillow 像素数据而非远程看图。不能声称评审者从未见过 prompt 中例值；几何计算和框选择**未使用任何真值串、推理结果或文字搜索**。[候选到达前的几何记录](../evidence/qa/independent_geometry.json)。
3. 对照 [M2 候选](../field/frame_141.map.json)：六个数字行、前导短笔画及同排后缀的包络均位于框内；②与左下邻行分离、⑤与左侧竖线分离。逐一比较[编号叠图](../field/frame_141.overlay.png)与原图：每个框上下外侧整行有描边，框内部像素未改。6/6 个候选原样接受，无回调调框。核准推理输入仅为原图和这些半开框；冻结件不含答案，也不是默认配置。

| 点 | [原图冻结框](../evidence/qa/frame_141.frozen.json) `[x0,y0,x1,y1)` |
|---|---|
| ① | `[385,565,456,584)` |
| ② | `[647,561,723,580)` |
| ③ | `[970,243,1049,263)` |
| ④ | `[1211,244,1291,263)` |
| ⑤ | `[1479,675,1514,694)` |
| ⑥ | `[1582,531,1634,550)` |

冻结 SHA-256 `b7c7c33d98e197b1ea8615e417c66092cae5fe8a8e4b5b2cf848aa33447bbd14` 已通知 M4 与 lead。输入、双方几何证据、叠图均绑定哈希；`tests/test_qa.py::test_frozen_field_geometry_is_bound_to_unmodified_inputs` 防止无声改动。

## FIELD-OCR：独立比对已保存输出

[逐点签署记录](../evidence/qa/field-results.json)绑定[模拟器原始输出索引](../evidence/field-ocr/results.json)、用户真值、冻结映射、源图、模型及字典哈希。Windows 原版 nncase/nncase-kpu 2.11.0 模拟器、RGB NCHW uint8；主机 Pillow 双线性和右下留黑近似板端预处理，不代表板端 AI2D 位精度。M4 完成并落盘后，QA 重新计算来源/六个 RGB crop/原始张量哈希，并用 `struct` 在主机从每个 `[104,1,13]` float32 张量独立重算贪心 CTC，六个解码均与已存原文一致。**按字符串严格相等**比较应用候选数值与用户答案，不补数字、不把 `null` 当 0。

| 点 | 用户真值 | 原始解码 | 数值文本 | 分类 |
|---|---|---|---|---|
| ① | `-5.89` | `-.` | 无 | 不可读 |
| ② | `-11.37` | `1.14..31` | 无 | 不可读 |
| ③ | `-19.93` | `-19.9301` | `-19.9301` | 读错 |
| ④ | `-86.94` | `3.0` | `3.0` | 读错（丢失负号） |
| ⑤ | `3.65` | `3.6` | `3.6` | 读错 |
| ⑥ | `4.65` | `4.55` | `4.55` | 读错 |

**分母：映射 6/6、模拟推理 6/6、精确匹配 0/6；不可读 2、读错 4、未映射 0、未运行 0。** 合法词法及粗略笔画质量未能挡住后四个错读，不得宣称可靠识别。未用此次结果回调或筛框。真机推理 0/6；不存在本次 40/60 cm 准确率。板端优先核验同一冻结输入的缩放/布局、原始张量与逐字符结果；另取带独立真值的实拍样本检验识别质量，再谈现场性能。

## 独立时序与集成回归

| ID | 原始反例 | 复测结论 |
|---|---|---|
| Q1 邮箱并发丢观测 | 控制先读 100，后台在队列摘取前发布采集于 101 的合法帧；旧版本在 100 判未来包并清队列，下一轮也拿不到。 | 先摘稳定批次再读时钟。用确定性抢占（不 sleep）验证两次 drain；合法帧未消失，M5 仍拒绝真正的未来包。 |
| Q2 活流中提前认定不可读 | ③从 0 至 2800 不可读，健康画面在 2999 采集、3010 才送达；旧版在 3000 空轮即报故障，而且拒收迟到的恢复。 | 新鲜窗内以新观测确认是否跨过持续时间，不拿旧故障样本外推当前帧。严重停更仍从末次有效采集追溯，不等第二个 3 秒；2999 恢复不响，下次新故障恰满才响。 |
| Q3 限值按钮接线疑点 | M7 发独立 `low/high`，中间版本控制器只接受 `select N:low/high`。 | 已有独立命令分支；重新设置限值并人工再开始的集成节点通过，物理触摸未验。 |

**42 个交叉模块用例通过**（[组合日志](../evidence/qa/host-tests.log)）；其中 QA 自有 **11** 个参数化实例。Q1/Q2 均先记录了失败再签修复，未跳过或弱化测试。中间整仓运行曾为 139 通过 / 1 失败：包构建缺 `DEPLOY.md`；交付文件齐备后 QA 再独立复跑，**整仓 146 passed，QA 路径 mypy strict、Ruff check/format 全通过**，见[执行记录](../evidence/qa/qa-execution.txt)。该复跑不覆盖 lead 的独立覆盖率门禁。主机复现：

```powershell
.venv/Scripts/python -m pytest -q --strict-markers tests/test_qa.py tests/test_m5.py tests/test_m6.py tests/test_integration.py
.venv/Scripts/python -m mypy --strict tests/test_qa.py
.venv/Scripts/python -m ruff check tests/test_qa.py
.venv/Scripts/python -m ruff format --check tests/test_qa.py
```

## 给主追踪矩阵的精确测试节点

节点写成 `文件::测试名`，均相对 `tests/`；无参数后缀的参数化函数表示运行该节点的全部实例。不是用一行“全测通过”替代断言。与现场有关的 R/D 行一律另列 HIL，不能以表中主机节点代填。

| 条款 | 主机复测节点 |
|---|---|
| R1、D1 | `test_m3.py::test_six_by_hand_in_order_then_wait_for_manual_start`；`test_integration.py::test_setup_trial_no_alarm_start_ack_reselect_late_old_round` |
| R2、R3、D3 | `test_qa.py::test_reselect_revokes_epoch_and_partial_timer[over-limit]`、`test_qa.py::test_reselect_revokes_epoch_and_partial_timer[unreadable]` |
| R4 | `test_m7.py::test_sound_sustained_until_ack_does_not_block_touch_or_refresh`；`test_integration.py::test_setup_trial_no_alarm_start_ack_reselect_late_old_round` |
| R5、D2 | 六个示例：`test_m4.py::test_numeric`；`test_m2.py::test_distinct_neighbor_patches_different_channels`；`test_qa.py::test_worker_uses_reselected_box_not_changing_old_position`。不称为模型现场结果。 |
| R6 | `test_m5.py::test_same_value_different_limits_exact_boundary_tail_zeros_and_snapshot` |
| R7 | `test_m5.py::test_short_outage_or_single_second_numeric_does_not_trigger`；`test_m5.py::test_1b_shift_direction_and_snapshot_from_qualifying_frame` |
| R8 | `test_qa.py::test_touching_limit_after_ack_resets_exactly_once` |
| R9、D4、3B | `test_m6.py::test_3b_one_ack_no_rotation_new_trigger`；`test_qa.py::test_same_capture_split_polls_confirm_cut[larger-first]` |
| R10 | `test_m6.py::test_same_instant_smallest_point`；`test_m5.py::test_first_unreadable_starts_on_capture_not_arrival_and_all_occluded` |
| R11 | `test_m6.py::test_snapshot_survives_recovery_and_same_direction_generation` |
| R12 | `test_m3.py::test_missing_last_high_cannot_start_zero_is_not_missing`；`test_m3.py::test_precision_equal_or_reverse_repair_without_losing_other_rows` |
| R13 | `test_integration.py::test_reselect_resets_both_timers_and_confirmation`；`test_m1.py::test_locked_during_alarm_and_revoke_on_reselect` |
| R14、2B | `test_m5.py::test_interrupted_high_never_accumulates_and_2b_rearms`；`test_m6.py::test_2b_and_fault_acknowledgement` |
| R15、D5 | `test_m1.py::test_self_check_failure_and_recovery`；`test_qa.py::test_single_point_replay_does_not_feed_watchdog`；`test_qa.py::test_worker_publication_after_clock_sample_survives_mailbox`；`test_worker.py::test_suspended_native_call_does_not_hold_control_or_ack`（后者仅主机替身） |
| R16 | `test_qa.py::test_capture_before_deadline_arrives_after_deadline`；`test_m4.py::test_pixels_independent_of_text`（合成质量反例，不是遮挡现场标定） |
| R17 | `test_qa.py::test_ack_covers_hidden_limit_and_visible_new_occlusion_once` |
| R18 | `test_m5.py::test_continuous_fault_then_readable_overlimit_rearms_no_repeat` |
| R19 | `test_m3.py::test_new_power_cycle_has_no_config`；`test_qa.py::test_worker_uses_reselected_box_not_changing_old_position`（只改变旧位置，检查真实工作线程产出的新轮六条观测） |
| 1B | `test_m5.py::test_1b_shift_direction_and_snapshot_from_qualifying_frame` |
| D6 | 实机测量项；主机测试不代理按距离的精度、误报漏报、资源及屏变→声延迟。 |

## 待实物签署

- 逐点逻辑停更测试同时推进预览帧与另五个点，向③注入旧轮、重复序号、无进展采集和未来数据。那只是“另外五点确有更新”的软件合同。真实工作线程按一个模型顺次计算；若 native 调用不返回，后续各点也不再产生完成事件。目标固件是否释放解释器调度、能否继续计时及处理确认，需独立板卡证明；不能用主机 CPython 线程证明。
- 未鉴定相机/拍摄距离，未授权写板，没有独立供电、物理声音/触摸、实测时延、内存、连续运行证据。单幅静态原图不能给出现场准确率或量化允差。
