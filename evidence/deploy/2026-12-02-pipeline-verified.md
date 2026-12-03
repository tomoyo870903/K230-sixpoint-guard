# 板端链路打通记录（2026-12-02）

**结论：软件链路在真机上完全打通。** 取景 → 拖框 → 裁剪 → 模型推理 → 解码 → 屏上显示，
端到端可操作。**模型精度不满足现场要求**，操作员决定重新训练。

## 本轮打通的时间线

| 步骤 | 结果 |
|---|---|
| 固件更换为亚博 2.9.0 | 模型 `LOAD OK`、真实推理 `INFER OK`，见 [兼容性记录](2026-12-01-nncase29-compat.md) |
| 屏 / 触摸 / 蜂鸣器 | 640×480、恒等映射、GPIO53→PWM5，见 [硬件核实](2026-12-01-h1-h2-bench.md) |
| 视频层绑定 | `LAYER_VIDEO0` 在新固件不存在 → 改为优先 `LAYER_VIDEO1`，并显式传 `chn=CAM_CHN_ID_0` |
| 预览布局 | 改为全屏预览（控件叠加），取景通道沿用厂商唯一验证过的 640×480 |
| 图像质量判据 | 亮度采样对 ulab `uint8` 标量溢出 → 先 `int()` 再乘权重 |
| 数字解析 | `startswith(("+","-"))` 在 MicroPython 抛 `TypeError` → 改为 `text[:1] in ("+","-")` |
| 试读 | 成功出数（操作员确认"完全能实现"） |

## 两个真实缺陷（已修，均有回归防护）

1. **ulab uint8 标量溢出**：`77 * roi[0,y,x]` 在 uint8 上回绕，导致亮度采样近似常数，
   质量判据恒判"no resolved strokes"。主机测试用的是 Python int，无法暴露。
2. **MicroPython 不支持元组前缀**：`str.startswith(("+","-"))` 在 CPython 合法、在 MicroPython
   抛 `TypeError: can't convert 'tuple' object to str implicitly`。该异常又被 `read()` 捕获成
   字符串，长期表现为"不可读"。已改为 `text[:1] in ("+","-")`，并新增静态检查测试
   `tests/test_delivery.py::test_board_sources_avoid_micropython_incompatible_forms`。

## 换模型准备

适配层已改为**读取模型自带 `img_size`**，不再写死 416×64；`nncase_version` 接受 2.9.0/2.11.0。
重训回来的新模型只需替换三个资源文件，不改代码。详见 [换模型流程](../docs/model-swap.md)。

## 遗留观察

- 退出时打印 `max control gap = 2086 ms`：控制循环有一次约 2 秒的停顿，位置未定位。
  六点监测跑起来后需重点观察，它直接影响 3 秒计时精度。可能来自媒体资源释放或摄像头调用。
- 20 cm 近距离拍摄时有明显屏幕反光，局部像素过曝，会吃掉笔画。属取景问题，需现场规避。

## 未验证

- 六点连续监测下的实际刷新率、最长控制间隔、内存占用
- 独立上电自启
- 40/60 cm 六点全开的识别准确率与端到端时延
- 新模型（待交付）
