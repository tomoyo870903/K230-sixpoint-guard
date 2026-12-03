"""Volatile six-point editor. No monitor, alarm or persistence side effects."""

from sixpoint.contracts import Box, Config, compare, parts


def _copy_box(box: Box) -> Box:
    return Box(box.x0, box.y0, box.x1, box.y1)


class _Draft:
    def __init__(self) -> None:
        self.box: Box | None = None
        self.reviewed = False
        self.low = ""
        self.high = ""


class Settings:
    def __init__(self) -> None:
        self._rows = [_Draft() for _ in range(6)]
        self.point = 1
        self.stage = "box"
        self.entry = ""
        self.trial_text = "待试读"
        self._token = 0
        self._readable = False

    def select(self, point: int, field: str = "box") -> None:
        """Choose one item to edit after the session permits entering settings."""
        if point not in range(1, 7) or field not in ("box", "low", "high"):
            raise ValueError("点号或编辑项无效")
        row = self._rows[point - 1]
        if field == "box":
            if row.box is None and any(
                not r.reviewed or not r.low or not r.high
                for r in self._rows[: point - 1]
            ):
                raise ValueError("请从左到右依次框选六点")
        elif not row.reviewed:
            raise ValueError("请先框选并核对该点试读值")
        elif field == "high" and not row.low:
            raise ValueError("请先输入下限")
        self.point, self.stage = point, field
        self.entry = row.low if field == "low" else row.high if field == "high" else ""
        self.trial_text = "待试读"
        self._readable = False

    def set_box(self, box: Box) -> int:
        """Accept an M2 source-pixel box, not a screen-pixel drag rectangle."""
        if self.stage not in ("box", "trial"):
            raise ValueError("请先进入框选页")
        row = self._rows[self.point - 1]
        row.box = _copy_box(box)
        row.reviewed = False
        self.stage, self.trial_text, self._readable = "trial", "待试读", False
        self._token += 1
        return self._token

    def trial(self, token: int, text: str | None) -> bool:
        """Deliver a single trial result. Late results never change the current page."""
        if self.stage != "trial" or token != self._token:
            return False
        if text is not None:
            try:
                parts(text)
            except ValueError:
                text = None
        self._readable = text is not None
        self.trial_text = text if text is not None else "不可读"
        return True

    def _advance(self) -> None:
        for point, row in enumerate(self._rows, 1):
            if not row.reviewed:
                self.select(point)
                return
            if not row.low or not row.high:
                self.select(point, "high" if row.low else "low")
                return
        self.stage, self.entry = "ready", ""

    def key(self, label: str) -> None:
        row = self._rows[self.point - 1]
        if self.stage == "trial":
            if label != "OK" or not self._readable:
                raise ValueError("请核对试读值；不可读时请重框或重试")
            row.reviewed = True
            self._advance()
            return
        if self.stage not in ("low", "high"):
            raise ValueError("当前未编辑限值")
        if label == "OK":
            try:
                parts(self.entry)
            except ValueError:
                raise ValueError("请输入完整十进制限值")
            low = self.entry if self.stage == "low" else row.low
            high = self.entry if self.stage == "high" else row.high
            if low and high and compare(low, high) > 0:
                raise ValueError("下限不能大于上限")
            row.low, row.high = low, high
            self._advance()
        elif label == "DEL":
            self.entry = self.entry[:-1]
        elif label == "CLEAR":
            self.entry = ""
        elif len(label) == 1 and "0" <= label <= "9":
            self.entry += label
        elif label in ("+", "-") and not self.entry:
            self.entry = label
        elif label == "." and "." not in self.entry:
            self.entry += "."
        else:
            raise ValueError("无效按键或符号位置")

    def configs(self) -> tuple[Config, ...]:
        """Fresh point-ordered snapshot for an explicit manual start only."""
        if self.stage != "ready":
            raise ValueError("未开始监测：请完成六点框选、试读和十二项限值")
        result: list[Config] = []
        for row in self._rows:
            if row.box is None or not row.reviewed or compare(row.low, row.high) > 0:
                raise ValueError("未开始监测：配置无效")
            result.append(Config(_copy_box(row.box), row.low, row.high))
        return tuple(result)
