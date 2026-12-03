# 让摄像头替你盯表：K230 六点越限报警器

# 这个应用是做什么的？
现在的许多工控软件都面临功能失效，功能缺失，并且迟迟等不来维护的情况。有的时候一个简单的锅炉水位温度监测功能也会失效，只能人工监督。时间长久后往往昏昏欲睡，对工作失去热情，整个人麻木不堪。还有可能失去对设备的监督，酿成重大事故。
基于K230的OCR检测模型，结合K230的视觉开发模块，可以实现辅助报警功能。框选监测对象，最多实现6点同时监测，让视觉大模型监督数值，并在数值超过警戒值之后自动通过蜂鸣器等外接设备自动报警。解放人的精力与时间。（项目自带小模型，效果有限，条件允许请尽量使用自己训练的模型，支持yolo5部署）

# 为何选择K230视觉开发模块？
1，成本低廉：K230是基于RISC-V架构处理器的全链路国产开发板，价格是同性能的ARM架构开发板价格的1/10。（对比openmv4）
2，维护调试简单：K230开发板基于RISC-V架构，开发环境与运行环境一致，开发环境基于CPython，运行环境基于RISC-V。同时支持 Linux SDK(C,C++)  mricopython(Canmv IDE)
3，性能强大：6tflops 等效算力
# 快速开始

- [验收报告](docs/acceptance.md)：软件、识别样本和真机分栏。
- [进度与交接](PROGRESS.md) · [逐条验收矩阵](docs/traceability.md) · [设备规程](docs/hil.md) · [部署条件](DEPLOY.md)
- [冻结的六个样本框](evidence/qa/frame_141.frozen.json)仅用于开发测评，不进入离线包。模型采用用户训练包，配置 416×64、非定长、nncase 2.11.0；没有使用检测模型。

## 从干净工作区复验（Windows）

需要 CPython 3.14（本次 3.14.5）。在本目录旁保留原 `../_model_inspect_train/`，相对结构与 [资产锁](assets.lock.json) 一致。保留 fixtures 和独立 QA 的冻结证据。环境仅用于主机，不装进 SD 包。

```powershell
py -3.14 -m venv .venv
.\.venv\Scripts\python -m pip install -r requirements-lock.txt
.\.venv\Scripts\Activate.ps1
python -m tools.accept
```

如系统禁止激活脚本，直接执行 `.\.venv\Scripts\python -m tools.accept`。一键入口逐项保存退出码和日志；有失败不会签署后续打包。各命令也可单独运行：

```text
python -m pytest -q --strict-markers --cov=sixpoint --cov-branch --cov-report=term-missing --cov-report=json:coverage.json
python -m mypy --strict .
python -m ruff check .
python -m ruff format --check .
python -m tools.core_gate
python -m tools.package
```

[打包工具](tools/package.py)按白名单校验只读训练包，逐项核对大小和 SHA-256，再校验 ZIP 内的字节与校验和；不会寻找设备。构建产物为 `dist/sixpoint-candidate.zip`。模拟器/现场脚本不随产品下板。

## 可操作的主机仿真

运行 `python -m tools.sim`。其输入为**模拟识别文本**，无摄像头、模型推理或实体声音。画布 640×480，只用于交互演练；不向正式产品注入任何设置。所有动作都手动：

```text
box 10 20 60 42
trial -1.20
key OK
key -
key 5
key OK
key 3
key OK
```

以上完成一个点的试读和范围 −5～3；依次配置其余五点，以 `start` 人工开始。`tick 500 2 4 0 0 0 0` 推进 500 ms 并交付六点数据，`?` 表示不可读，`_` 表示该点没有新结果；`tick 500` 只推进时钟。演练的新鲜度为 1000 ms，非现场参数。`ack` 确认，`settings` 全部暂停，`select 3:high` 编辑③上限，`key CLEAR` 清空；`quit` 退出。真正板端仅使用触摸。

## 板端约束

[板级装配](sixpoint/board.py)只运行真实适配器，不会回退到仿真。控制循环与采集/推理线程分开，邮箱只传当前轮观测，持有图像直至 ROI 推理结束；显示使用独立视频预览层。每点故障和阈值按采集时刻而非固定帧数。清晰合法的替代数字无法识别来源，看清数字不等于来源可信。请以 [时序说明](docs/m5.md)、[OCR 验证说明](docs/m4.md) 与 [HIL 步骤](docs/hil.md) 的验证边界为准。


## 4. 免责声明
Six-point screen-reading alarm on CanMV K230 (MicroPython): six manual ROIs, twelve limits, per-point independent timing for over-limit / unreadable / stale readings. 147 host tests, mypy --strict, 96% branch coverage, deterministic offline packaging. Recognition reliability is NOT signed off — development candidate only.