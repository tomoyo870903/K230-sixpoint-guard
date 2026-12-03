# 亚博 2.9.0 镜像：蜂鸣器与接口证据

**来源：** 操作员提供的 `CanMV_K230_YAHBOOM_micropython_local_nncase_v2.9.0.img`，650117120 字节，
SHA-256 `e311149a27ab91b409c2d7be76d7a06471d62903e3241751cb4f385d93d67610`。
**处理方式：** 仅主机只读解析（MBR → FAT16 分区 → 目录/文件），未写设备、未刷机、未修改镜像。

## 镜像结构

| 分区 | 起始 LBA | 类型 | 内容 |
|---|---|---|---|
| 0 | 225280 | FAT16 | 引导相关：`BIN/`、`PRELOAD/`、`GC2093*.XML/JSO` 等 |
| 1 | 245760 | FAT16 | 系统卡：`MAIN.PY`、`BOOT.PY`、`YBUTILS/`、`LIBS/`、`KMODEL/`、`CONFIGS/`、`SDCARD/` 等 |

`VERSION.TXT`：`SDCard K230 NO.60 , Version: 1.4.3, Released 20260120`。
该镜像自带 **nncase 2.9.0**（文件名与板上 `nncase_runtime.version()` 实测 2.9.0 一致），
与用户训练包模型的 2.11.0 编译环境不同。

## 蜂鸣器硬件依据（关键）

`YBUTILS/YBBUZZER.PY`（941 字节）原文关键行：

```python
from machine import PWM
from machine import FPIOA


class YbBuzzer:
    def __init__(self):
        self._fpioa = FPIOA()
        self._pwm_num = 5
        self._pin_num = 53
        self._fpioa.set_function(self._pin_num, FPIOA.PWM0 + self._pwm_num)
        self._pwm = PWM(self._pwm_num)
```

结论：板载蜂鸣器为 **GPIO 53 经 FPIOA 复用为 PWM5 通道**，不是"直连引脚"。
因此正确的初始化顺序是：先 `FPIOA().set_function(53, FPIOA.PWM0 + 5)`，再 `PWM(5, freq=..., duty=0)`。
原实现的 `PWM(pin)` 直连写法在这块板上不成立，已按此证据改为通道 + 复用引脚两个字段。

厂商把 `beep()` 做成"响一段再 duty(0)"的阻塞调用；本应用不复用该封装，声音由控制循环
按仲裁结果直接开关占空比，不等待音长。

## 其它已确认事实

| 项 | 结果 | 含义 |
|---|---|---|
| `MAIN.PY` | 调用 `ybUtils.YbKey`，未按键则 `ybMain.main.start()` | 这是厂商 GUI 开机入口。本应用**不得覆盖**它，只能另建目录与入口 |
| `KMODEL/` | 自带 30+ 个 `.kmodel`（含 13MB `OCR_RE~1.KMO`） | **不是**用户训练包模型，禁止替换使用 |
| `LIBS/AIBASE.PY` | `nn.kpu()` → `load_kmodel(path)` → `set_input_tensor` → `run()` → `get_output_tensor(i).to_numpy()` | 2.9 的推理调用面，可用于兼容性验证 |
| 模型文件头 | 用户模型与 2.9 自带模型同为 `LDMK` 格式版本 7，仅一处字段 14 vs 13 | 格式层面相近，**是否可执行必须实测**，不得据此推断兼容 |

## 本次未做

- 未在板上加载用户模型做推理（结果未回传）
- 未验证实际发声、未验证屏触摸坐标
- 未把 2.9 镜像用于任何部署或替换

## 代码影响

- `sixpoint/panel.py`：`BoardConfig` 由 `pwm_pin` 改为 `pwm_channel` + `fpioa_pin`，`open()` 先
  `FPIOA().set_function(...)` 再 `PWM(channel, ...)`。
- `sixpoint/board.py`：`site.json` 字段同步改名并新增 `fpioa_pin`。
- `tools/hil_probe.py`：`short_tone(channel, fpioa_pin, freq, duty)`。
- `stubs/machine.pyi`：补充 `FPIOA` 精确类型。
- 主机门禁全绿（pytest / mypy strict / ruff / format / 核心分支覆盖 / 打包）。
