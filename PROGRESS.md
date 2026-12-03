# 工程进度与复验入口

主负责人 lead；需求 §4 的行号、设计 §5/§7 子项见 [逐条追踪](docs/traceability.md)。v1 契约：①～⑥、原图半开框、未回绕单调毫秒、轮次/采集序号/时间戳、保留尾零的可信数字串（无则 None）。首轮先立契约与测试替身，再创建并派发 M1～M7 七个独立负责人；QA 不写产品。下列“已验证”仅指该行范围，不扩展到子表中的物理项。

|ID / 条款|依赖|负责人 / 允许写入|状态|证据、阻塞或下一步|
|---|---|---|---|---|
|M1 会话，R1–3/13/15/19|契约|m1：sixpoint/session.py、tests/test_m1.py、docs/m1.md|已验证|自检、双向隔离快照、人工开始及轮次撤销；[模块记录](docs/m1.md)。H8 单独未验证。|
|M2 取景，R5/15/19、D2|契约/几何|m2：sixpoint/mapping.py、tests/test_m2.py、docs/m2.md|已验证|裁边/黑边、旋转/镜像、近邻及断流；[模块记录](docs/m2.md)。H3 核实通道同视场。|
|M3 设置，R1–3/12/13/19|契约|m3：sixpoint/settings.py、tests/test_m3.py、docs/m3.md|已验证|单次试读令牌、十二个限值、修改只影响选中项；[模块记录](docs/m3.md)。H1 实屏命中另测。|
|M4 识别，R5/16、D2/5|契约/训练包|m4：sixpoint/recognition.py、tests/test_m4.py、stubs/libs、tools/field_ocr.py、docs/m4.md|已验证|适配与解析通过；非模型正确率签收。[接口/盲测记录](docs/m4.md)。可靠性拆到 OCR-QUAL。|
|M5 时间，R6–18、1B/2B|契约|m5：sixpoint/timing.py、tests/test_m5.py、docs/m5.md|已验证|[核心门禁](evidence/gates/core.log)；QA 修正2999ms恢复晚到，确认前排空已成立事件。[时序口径](docs/m5.md)。|
|M6 仲裁，R8–11/17/18、3B|契约/时间段代次|m6：sixpoint/arbiter.py、tests/test_m6.py、docs/m6.md（lead 代落盘）|已验证|[核心门禁](evidence/gates/core.log)；覆盖同刻排序、锁屏保值、恢复提示、确认截止与3B。|
|M7 板级输出，R4/15、D1/4/6|M3/M6 接口、板卡资料|m7：sixpoint/panel.py、tests/test_m7.py、tools/hil_probe.py、stubs/image.pyi、machine.pyi、media/、docs/m7.md、hil.md|已验证|仅适配器与替身。真实屏、声和触摸见 FIELD-HIL。[来源和端口](docs/m7.md)。|
|FIELD-MAP，§1.3|输入哈希|m2 写 field/，qa 写 evidence/qa/|已验证|两张图非同一裁边/视角；6/6 复核冻结，[候选叠图](field/frame_141.overlay.png)、[冻结清单](evidence/qa/frame_141.frozen.json)。未用 OCR 或答案调框。|
|FIELD-OCR，§1.3|FIELD-MAP 冻结、模拟器|m4 写 evidence/field-ocr/，qa 独立评分|已验证|实验已执行，不代表识别达标。[原始输出](evidence/field-ocr/results.json)、[独立比对](evidence/qa/field-results.json)：匹配0/6，不可读2，读错4。|
|OCR-QUAL，设计§6|更多有真值的真实画面、板端同裁剪对照|m4 + m7|阻塞|本张图四个错数仍通过初步质量检查，不能签署可信读数；不得回看答案调框或换模型。先做H4，另取独立样本验证遮挡、数字/符号及误漏报。|
|FIELD-HIL，§1、§5、§6|授权/硬件身份/备份恢复/可观测台架|m7 唯一板卡负责人；docs/hil.md|阻塞|此次没有设备操作授权/物理观测，未连接；先 H0–H3，再 H4 同框、H5–H7 两距离及失效，最后 H8–H9 自启恢复。|
|BRINGUP-1 固件路线|板端实测|lead|已验证|操作员刷入亚博 2.9.0 镜像；模型 `LOAD OK` + 真实推理 `INFER OK`，字典 13 项；版本闸门改为接受 2.9/2.11。证据：[兼容性实测](evidence/deploy/2026-12-01-nncase29-compat.md)。|
|BRINGUP-2 硬件参数|BRINGUP-1|lead|已验证（读代码，未经物理复核）|面板 ST7701 640×480、`TOUCH(0)`、`configs/sys_config.json` ch1=640×480；蜂鸣器 GPIO53→FPIOA→PWM5。来源：[厂商代码证据](evidence/deploy/2026-12-01-yahboom-buzzer-evidence.md)。|
|BRINGUP-3 屏与触摸实测|BRINGUP-2|操作员 + lead|进行中|下一步：`hil_probe.screen('ST7701',640,480,0,20000)`，记录物理画面、`touch raw` 原始 x/y，据此写 `site.json` 与 `swap_xy/flip_x/flip_y`。|
|BRINGUP-4 采集通道尺寸|BRINGUP-3|操作员 + lead|待开始|`BoardConfig` 要求预览通道与 viewport 同宽高比；需实测 sensor 是否接受 640×320 一类非标准尺寸，再定 viewport 与 frame_width/frame_height。|
|QA / task-8/9，§5|M1–M7、冻结框|qa：tests/test_qa.py、docs/qa.md、evidence/qa/；m1：tests/test_worker.py|已验证|晚到恢复、邮箱提交竞态、卡调用时确认、改新框后旧位置无效等均复测；[QA说明](docs/qa.md)。|
|集成与交付，§5–6|上述软件项|lead：契约、装配、工程配置、集成测试、打包、清单、报告|已验证|[门禁日志](evidence/gates/summary.json)、[验收边界](docs/acceptance.md)；下一项是有条件的 H4 板端对照，不批准现场投用。|
