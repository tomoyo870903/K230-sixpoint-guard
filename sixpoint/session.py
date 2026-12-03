"""In-memory lifecycle for one power-on. Only start() enables monitoring."""

from sixpoint.contracts import Box, Config, compare


def _snapshot(config: Config) -> Config:
    box = config.box
    return Config(Box(box.x0, box.y0, box.x1, box.y1), config.low, config.high)


class Session:
    def __init__(self) -> None:
        self._epoch = 0
        self._monitoring = False
        self._configs: tuple[Config, ...] = ()
        self._reason: str | None = "未监测：等待摄像头和模型自检"

    @property
    def epoch(self) -> int:
        return self._epoch

    @property
    def monitoring(self) -> bool:
        return self._monitoring

    @property
    def configs(self) -> tuple[Config, ...]:
        return tuple(_snapshot(c) for c in self._configs)

    @property
    def reason(self) -> str | None:
        """Startup gate: None means self-check passed, not that monitoring started."""
        return self._reason

    def check(self, camera_error: str | None, model_error: str | None) -> None:
        if self._monitoring:
            raise ValueError("监测中不可重新执行启动自检")
        errors = []
        if camera_error is not None:
            errors.append("摄像头：" + (camera_error or "无法取图"))
        if model_error is not None:
            errors.append("模型：" + (model_error or "加载失败"))
        self._reason = "未监测：" + "；".join(errors) if errors else None

    def start(self, configs: tuple[Config, ...]) -> int:
        if self._monitoring:
            raise ValueError("已经开始监测")
        if self._reason is not None:
            raise ValueError(self._reason)
        if len(configs) != 6:
            raise ValueError("需要六点配置")
        frozen = tuple(_snapshot(c) for c in configs)
        for point, config in enumerate(frozen, 1):
            try:
                order = compare(config.low, config.high)
            except ValueError:
                raise ValueError(f"点{point}：限值不是有效十进制数")
            if order > 0:
                raise ValueError(f"点{point}：下限大于上限")
        self._configs = frozen
        self._epoch += 1
        self._monitoring = True
        return self._epoch

    def reselect(self, sounding: bool) -> bool:
        if sounding:
            return False
        if self._monitoring:
            self._monitoring = False
            self._epoch += 1
        return True
