class Clock:
    def __init__(self) -> None:
        self.now = 0

    def advance(self, ms: int) -> None:
        if ms < 0:
            raise ValueError("monotonic")
        self.now += ms


class Port:
    def __init__(self) -> None:
        self.items: list[object] = []

    def send(self, item: object) -> None:
        self.items.append(item)

    def poll(self) -> object | None:
        return self.items.pop(0) if self.items else None
