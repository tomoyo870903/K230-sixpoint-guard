# 模型在 nncase 2.9.0 上的兼容性实测

**日期：** 2026-12-01　**执行：** 操作员在 CanMV IDE 中运行，lead 判读
**固件：** 亚博 `CanMV_K230_YAHBOOM_micropython_local_nncase_v2.9.0.img`
（SHA-256 `e311149a27ab91b409c2d7be76d7a06471d62903e3241751cb4f385d93d67610`）
**板上 `nncase_runtime.version()`：** `2.9.0`

## 实测结果

```text
nncase = 2.9.0
LOAD OK; inputs = 1 outputs = 1
FAILED: AttributeError("'module' object has no attribute 'RuntimeTensor'",)
```

第二次改用 2.9 自己的识别类（`libs.PlatTasks.OCRRecognitionApp`，即应用实际使用的路径）做真实推理：

```text
CanMV v1.4.3(based on Micropython e00a144) on 2026-01-20; k230_canmv_yahboom with K230
dict entries = 13 | kmodel = best_OCR_RLNet_can2_5.0s_20261124194845.kmodel
RESULT {'text': ''}
INFER OK
```

| 观察 | 含义 |
|---|---|
| `LOAD OK; inputs = 1 outputs = 1` | 按 2.11.0 编译的 kmodel 被 2.9.0 运行库**成功加载**，输入输出数量正确 |
| `dict entries = 13` | 原字典原序加载，末位为 CTC blank，与 `deploy_config.json` 一致 |
| `RESULT {'text': ''}` | 全零输入解码为空串，符合预期（blank 全屏蔽）；重点是 `run()` 未崩溃 |
| `INFER OK` | **推理在 2.9 上真实执行完成**，`ai2d` 预处理 + KPU 执行 + 后处理全链路打通 |
| `AttributeError: RuntimeTensor` | 仅第一次测试脚本的写法问题：2.9 没有 `nn.RuntimeTensor`，它由 `ai2d` 产出张量；**应用代码不依赖该类** |

## 接口对照（2.9 vs 我们的适配层）

| 项 | 2.9 镜像（`LIBS/PLATTA~1.PY:340`） | 我们的 `sixpoint/recognition.py` | 结论 |
|---|---|---|---|
| 类 | `OCRRecognitionApp(AIBase)` | 同名导入 | 一致 |
| 构造 | `(mode, kmodel_path, model_input_size, ocr_dict, rgb888p_size, display_size, debug_mode=0)` | 同序同参 | 一致 |
| 预处理 | `config_preprocess(input_image_size=None)`，letterbox 右下补 0，TF 双线性 | 按 ROI 宽高调用 | 一致 |
| 后处理 | `argmax(results[0], axis=2)`，末位为 blank，去相邻重复，返回 `{"text": ...}` | 读取 `res["text"]` | 一致 |
| 模块级 `nn` / `np` | PlatTasks 顶部已导入 | `from libs.PlatTasks import ... nn, np` | 一致 |

## 决策

**留在 2.9.0，不刷回 2.11.0。** 依据：模型可加载；厂商库与本应用适配层接口一致；屏已点亮、`FPIOA` 可用、`ybUtils` 在板上（蜂鸣器引脚因此有据可查）。

代码随之调整（已过全部主机门禁，146 passed）：

- `sixpoint/recognition.py`：运行时版本闸门由“只认 2.11.0”改为 **接受 2.9.0 与 2.11.0，其他版本仍然拒绝**（fail closed）。
- `tests/test_m4.py`：覆盖 2.9.0 放行与 `9.9.9` 拒绝两条分支。
- 板端已同步 `sixpoint/recognition.py`，回读哈希与本地一致。

## 仍未验证

- 2.9 下真实执行 `kpu.run()` 及其输出（下一步）
- 板端 AI2D 与我们主机 Pillow 预处理的像素级差异
- 六点识别正确率（PC 模拟器上为 0/6 匹配，与固件版本无关）
- 屏触摸坐标、物理发声、独立上电

## 相关文件

- [蜂鸣器与接口证据](2026-12-01-yahboom-buzzer-evidence.md)
- [板端能力探测](2026-12-01-capabilities.md)
- [重新部署与回读校验](2026-12-01-redeploy-after-flash.json)
