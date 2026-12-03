# 板端自检输出（H0 前的能力探测）

**采集方式：** CanMV IDE 串口 REPL 执行 `tools/hil_probe.py::capabilities()`，只打印，不点屏、不发声、不做任何外设写操作。
**时间：** 2026-12-01（操作员粘贴输出，lead 记录）。

## 原始输出

```text
firmware (sysname='rt-smart', nodename='rt-smart', release='v1.8-85-g80daa49',
 version='v1.8-85-g80daa49 on 2026-11-30', machine='k230_canmv_v3p0')
 (name='micropython', version=(1, 21, 0), _machine='k230_canmv_v3p0 with K230', _mpy=262)
media.display Display import only
media.sensor Sensor import only
machine TOUCH import only
machine PWM import only
image Image import only
ybUtils.YbBuzzer unavailable: no module named 'ybUtils'
nncase_runtime version 2.11.0
CanMV v1.8-85-g80daa49(based on Micropython e00a144) on 2026-11-30; k230_canmv_v3p0 with K230
```

## 与基线对照

| 项 | 基线（prompt §1.1） | 本次实测 | 结论 |
|---|---|---|---|
| 固件 | CanMV v1.8-85-g80daa49 / MicroPython 1.21.0 / k230_canmv_v3p0 | 一致 | 匹配 |
| nncase 运行库 | 2.11.0 | 2.11.0 | 与 `deploy_config.json` 对齐 |
| Display / Sensor / TOUCH / PWM / Image | 可导入 | 均可导入 | 仅“可导入”，**不证明**屏已点亮、触摸有坐标、蜂鸣器能响 |
| `ybUtils` | 未知 | **不存在** | 见下 |

## 关键结论

1. **`ybUtils` 缺失。** 厂商 `02.Basic/03.1_buzzer.py` 依赖 `YbBuzzer`，`01.start/main.py` 依赖 `ybMain`/`YbKey`，在本镜像上均不可用。因此：
   - 不能沿用 `YbBuzzer` 的限时发声接口，蜂鸣器必须走 `machine.PWM` 直驱，**引脚仍需硬件依据**；
   - 厂商 `01.start` 入口**不是**本板可用的回滚/自启方案，与需求文档 §1.2 的警告一致。
   - 本应用不受影响：`sixpoint/panel.py` 只用 `machine.PWM`，不 import `ybUtils`。
2. 显示/触摸参数来自本板配套例程（`02.Basic/17.sensor.py`、`16.touch.py`）：ST7701、640×480、`TOUCH(0)`、`to_ide=True`。这些是**例程配置**，仍需物理画面对照才能作为 `site.json` 值。
3. 当前**未**执行：点亮屏、触摸取坐标、蜂鸣器发声、模型加载、任何写入。

## 未验证（保持未验证）

- 物理 LCD 是否点亮、真实分辨率与方向
- 触摸四角与相邻框坐标，`swap_xy/flip_x/flip_y`
- 板载蜂鸣器器件类型、直连 PWM 管脚、频率与占空比
- 摄像头出图、模型在板上加载与推理
