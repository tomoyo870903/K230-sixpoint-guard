# 条款追踪与证据

R01–19 对应 [需求 §4](proposal.md) 表自上而下各行（65–83）；D01–06 对应[概要设计 §5](K230六点辅助报警器-概要设计-评审稿.md)表各行（84–89）；1B/2B/3B 对应设计 §7（105–107）。每项的主机结论只覆盖所列断言；物理行为单独列行。节点可直接交给 pytest；最终执行见 [运行日志](../evidence/gates/pytest.log)。

|条款 / 层次|行为|模块|定位证据|结果|
|---|---|---|---|---|
|R01-SW|人工开始之前不鸣响|1,3,5|`tests/test_integration.py::test_setup_trial_no_alarm_start_ack_reselect_late_old_round`|主机通过；不含现场性能|
|R01-HIL|人工开始之前不鸣响（实物）|1,3,5|[规程 H3](hil.md)|未验证；无授权台架及录像|
|R02-SW|重选时所有点暂停|1,3,5|`tests/test_qa.py::test_reselect_revokes_epoch_and_partial_timer`|主机通过；不含现场性能|
|R02-HIL|重选时所有点暂停（实物）|1,3,5|[规程 H3](hil.md)|未验证；无授权台架及录像|
|R03-SW|重选后两类计时清零|1,5|`tests/test_integration.py::test_reselect_resets_both_timers_and_confirmation`|主机通过；不含现场性能|
|R03-HIL|重选后两类计时清零（实物）|1,5|[规程 H3](hil.md)|未验证；无授权台架及录像|
|R04-SW|预览、报警值和故障提示、确认按钮|6,7|`tests/test_m7.py::test_sound_sustained_until_ack_does_not_block_touch_or_refresh`|主机通过；不含现场性能|
|R04-HIL|预览、报警值和故障提示、确认按钮（实物）|6,7|[规程 H1/H2/H5](hil.md)|未验证；无授权台架及录像|
|R05-SW|六个示例文本及显示格式|2,4|`tests/test_m4.py::test_numeric`|主机通过；不含现场性能|
|R05-HIL|六个示例文本及显示格式（实物）|2,4|[规程 H3/H4/H5](hil.md)|未验证；无授权台架及录像|
|R06-SW|同值不同限、触边等限|4,5|`tests/test_m5.py::test_same_value_different_limits_exact_boundary_tail_zeros_and_snapshot`|主机通过；不含现场性能|
|R06-HIL|同值不同限、触边等限（实物）|4,5|[规程 H5](hil.md)|未验证；无授权台架及录像|
|R07-SW|短越限、持续高与低|5|`tests/test_m5.py::test_short_outage_or_single_second_numeric_does_not_trigger`；`tests/test_m5.py::test_1b_shift_direction_and_snapshot_from_qualifying_frame`|主机通过；不含现场性能|
|R07-HIL|短越限、持续高与低（实物）|5|[规程 H5/H7](hil.md)|未验证；无授权台架及录像|
|R08-SW|确认后可靠触边恢复再报|5,6|`tests/test_qa.py::test_touching_limit_after_ack_resets_exactly_once`|主机通过；不含现场性能|
|R08-HIL|确认后可靠触边恢复再报（实物）|5,6|[规程 H5](hil.md)|未验证；无授权台架及录像|
|R09-SW|④先于①、确认后③重响|5,6,7|`tests/test_m6.py::test_3b_one_ack_no_rotation_new_trigger`|主机通过；不含现场性能|
|R09-HIL|④先于①、确认后③重响（实物）|5,6,7|[规程 H5/H2](hil.md)|未验证；无授权台架及录像|
|R10-SW|同刻选②，遮六点选①|5,6|`tests/test_m6.py::test_same_instant_smallest_point`；`tests/test_qa.py::test_same_capture_split_polls_confirm_cut`|主机通过；不含现场性能|
|R10-HIL|同刻选②，遮六点选①（实物）|5,6|[规程 H5](hil.md)|未验证；无授权台架及录像|
|R11-SW|恢复不消音且保留触发值|5,6,7|`tests/test_m6.py::test_snapshot_survives_recovery_and_same_direction_generation`|主机通过；不含现场性能|
|R11-HIL|恢复不消音且保留触发值（实物）|5,6,7|[规程 H2/H5](hil.md)|未验证；无授权台架及录像|
|R12-SW|试读、缺项/倒置不启、相等允许|1,3|`tests/test_m3.py::test_missing_last_high_cannot_start_zero_is_not_missing`；`tests/test_m3.py::test_precision_equal_or_reverse_repair_without_losing_other_rows`|主机通过；不含现场性能|
|R12-HIL|试读、缺项/倒置不启、相等允许（实物）|1,3|[规程 H1/H3](hil.md)|未验证；无授权台架及录像|
|R13-SW|鸣响禁设置、修改单项不丢配置、新轮不抑制|1,3,5,6|`tests/test_integration.py::test_reselect_resets_both_timers_and_confirmation`；`tests/test_m1.py::test_locked_during_alarm_and_revoke_on_reselect`|主机通过；不含现场性能|
|R13-HIL|鸣响禁设置、修改单项不丢配置、新轮不抑制（实物）|1,3,5,6|[规程 H3/H5](hil.md)|未验证；无授权台架及录像|
|R14-SW|越限2秒→不可读1秒→越限重新计时|4,5|`tests/test_m5.py::test_interrupted_high_never_accumulates_and_2b_rearms`|主机通过；不含现场性能|
|R14-HIL|越限2秒→不可读1秒→越限重新计时（实物）|4,5|[规程 H5](hil.md)|未验证；无授权台架及录像|
|R15-SW|启动失败禁启、运行断流/推理不返|1,2,4,5,7|`tests/test_worker.py::test_worker_publishes_failed_boot_and_releases_model`；`tests/test_worker.py::test_suspended_native_call_does_not_hold_control_or_ack`；`tests/test_qa.py::test_single_point_replay_does_not_feed_watchdog`|主机通过；不含现场性能|
|R15-HIL|启动失败禁启、运行断流/推理不返（实物）|1,2,4,5,7|[规程 H6](hil.md)|未验证；无授权台架及录像|
|R16-SW|局部及全遮挡，短遮不报|4,5,6|`tests/test_m5.py::test_first_unreadable_starts_on_capture_not_arrival_and_all_occluded`；`tests/test_qa.py::test_capture_before_deadline_arrives_after_deadline`；`tests/test_m4.py::test_pixels_independent_of_text`|主机通过；不含现场性能|
|R16-HIL|局部及全遮挡，短遮不报（实物）|4,5,6|[规程 H4/H5/H6](hil.md)|未验证；无授权台架及录像|
|R17-SW|新故障重响、一次确认隐藏事件|5,6|`tests/test_qa.py::test_ack_covers_hidden_limit_and_visible_new_occlusion_once`|主机通过；不含现场性能|
|R17-HIL|新故障重响、一次确认隐藏事件（实物）|5,6|[规程 H5](hil.md)|未验证；无授权台架及录像|
|R18-SW|确认故障后恢复可读但越限|5,6|`tests/test_m5.py::test_continuous_fault_then_readable_overlimit_rearms_no_repeat`|主机通过；不含现场性能|
|R18-HIL|确认故障后恢复可读但越限（实物）|5,6|[规程 H5](hil.md)|未验证；无授权台架及录像|
|R19-SW|冷启动为空、旧框变化无效|1,2,3,4|`tests/test_m3.py::test_new_power_cycle_has_no_config`；`tests/test_qa.py::test_worker_uses_reselected_box_not_changing_old_position`|主机通过；不含现场性能|
|R19-HIL|冷启动为空、旧框变化无效（实物）|1,2,3,4|[规程 H3/H8](hil.md)|未验证；无授权台架及录像|
|D01-SW|独立启动与设置|1,3,7|`tests/test_m1.py::test_cold_boot_checked_but_requires_manual_start`；`tests/test_m3.py::test_six_by_hand_in_order_then_wait_for_manual_start`|主机通过；不含现场性能|
|D01-HIL|独立启动与设置（实物）|1,3,7|[规程 H1/H3/H8](hil.md)|未验证；无授权台架及录像|
|D02-SW|距离、近邻、六点与重选|2,3,4|`tests/test_m2.py::test_distinct_neighbor_patches_different_channels`；`tests/test_qa.py::test_worker_uses_reselected_box_not_changing_old_position`；`tests/test_m4.py::test_numeric`|主机通过；不含现场性能|
|D02-HIL|距离、近邻、六点与重选（实物）|2,3,4|[规程 H3/H4/H5](hil.md)|未验证；无授权台架及录像|
|D03-SW|独立比较、两类计时|1,4,5|`tests/test_m5.py::test_same_value_different_limits_exact_boundary_tail_zeros_and_snapshot`；`tests/test_integration.py::test_reselect_resets_both_timers_and_confirmation`|主机通过；不含现场性能|
|D03-HIL|独立比较、两类计时（实物）|1,4,5|[规程 H3/H5](hil.md)|未验证；无授权台架及录像|
|D04-SW|仲裁排序、复原与确认|5,6,7|`tests/test_m6.py::test_logical_time_not_return_order`；`tests/test_m6.py::test_3b_one_ack_no_rotation_new_trigger`|主机通过；不含现场性能|
|D04-HIL|仲裁排序、复原与确认（实物）|5,6,7|[规程 H2/H5](hil.md)|未验证；无授权台架及录像|
|D05-SW|单点、整流、遮挡与恢复|1,4,5,6,7|`tests/test_worker.py::test_suspended_native_call_does_not_hold_control_or_ack`；`tests/test_qa.py::test_single_point_replay_does_not_feed_watchdog`；`tests/test_m5.py::test_fault_matures_at_recovery_and_same_kind_gets_new_generation`|主机通过；不含现场性能|
|D05-HIL|单点、整流、遮挡与恢复（实物）|1,4,5,6,7|[规程 H4/H6](hil.md)|未验证；无授权台架及录像|
|D06-SW|真实时延、误漏报、内存及运行时长|1–7|`tests/test_m7.py::test_hil_probe_is_bounded_and_stage_separated`|主机通过；不含现场性能|
|D06-HIL|真实时延、误漏报、内存及运行时长（实物）|1–7|[规程 H5/H7](hil.md)|未验证；无授权台架及录像|
|1B-SW|高转低另起三秒|5|`tests/test_m5.py::test_1b_shift_direction_and_snapshot_from_qualifying_frame`|主机通过；不含现场性能|
|1B-HIL|高转低另起三秒（实物）|5|[规程 H5](hil.md)|未验证；无授权台架及录像|
|2B-SW|确认越限后短遮恢复同向重计|4,5,6|`tests/test_m5.py::test_interrupted_high_never_accumulates_and_2b_rearms`；`tests/test_m6.py::test_2b_and_fault_acknowledgement`|主机通过；不含现场性能|
|2B-HIL|确认越限后短遮恢复同向重计（实物）|4,5,6|[规程 H5](hil.md)|未验证；无授权台架及录像|
|3B-SW|确认后的展示点恢复、不轮播|5,6,7|`tests/test_m6.py::test_3b_one_ack_no_rotation_new_trigger`|主机通过；不含现场性能|
|3B-HIL|确认后的展示点恢复、不轮播（实物）|5,6,7|[规程 H5](hil.md)|未验证；无授权台架及录像|

## 外部输入与使用界限

- 用户两张图、原始标签与独立冻结记录：见 [QA 冻结文件](../evidence/qa/frame_141.frozen.json)。坐标不来自识别或真值。
- 指定的相邻训练包：见 [来源与哈希](../assets.lock.json)。原始模型、配置与字典进入包，其余仅核对。
- 用户板卡资料与未压缩镜像：见 [接口证据](m7.md)。例程为调用依据，不是实测；USB 身份记录与固件版本不证明 LCD、蜂鸣器或自启已通过。
- [PC 单图实际推理](../evidence/field-ocr/results.json)与 R05 的字符串解析单测不同。四个合法错数、两个不可读，不能用语法正确代替 OCR 可信，更不能用未知距离单帧推算现场准确率。
- 人工识别替代数字来源，整板失电不保证发声。需求未定的误漏报门槛、延迟容差、持续运行时长均未擅自设定。
