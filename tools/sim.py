"""Interactive, explicitly host-only simulator. Time advances only on `tick`."""

from sixpoint.contracts import Box, Observation
from sixpoint.controller import Controller
from sixpoint.mapping import PreviewMap


class Simulator:
    def __init__(self) -> None:
        self.app = Controller(PreviewMap(640, 480, Box(0, 0, 640, 480)), 1000)
        self.app.check(None, None)
        self.now = self.seq = 0

    def execute(self, line: str) -> str:
        args = line.split()
        if not args:
            raise ValueError("请输入命令")
        cmd, args = args[0], args[1:]
        app = self.app
        if cmd == "box" and len(args) == 4:
            x0, y0, x1, y1 = map(int, args)
            app.action(cmd, "", Box(x0, y0, x1, y1), self.now)
        elif (
            cmd == "trial"
            and len(args) == 1
            and app.work is not None
            and app.work.box is not None
        ):
            app.trial(app.work.token, None if args[0] == "?" else args[0])
        elif cmd == "tick" and len(args) in (1, 7):
            delta = int(args[0])
            if delta < 0:
                raise ValueError("时钟不能倒退")
            self.now += delta
            self.seq += 1
            app.tick(
                self.now,
                [
                    Observation(
                        app.session.epoch,
                        i,
                        self.seq,
                        self.now,
                        None if v == "?" else v,
                    )
                    for i, v in enumerate(args[1:], 1)
                    if v != "_"
                ],
            )
        elif cmd in ("key", "select") and len(args) == 1:
            app.action(cmd, args[0], None, self.now)
        elif cmd in ("ack", "settings", "start", "low", "high") and not args:
            app.action(cmd, "", None, self.now)
        else:
            raise ValueError("无效命令、参数或阶段")
        stage = "monitor" if app.session.monitoring else app.settings.stage
        return f"{self.now}ms | {stage} 点{app.settings.point} {app.settings.trial_text} {app.settings.entry} | 声音请求={app.sounding} {app.alarm()} {app.notice}"


def main() -> None:
    sim = Simulator()
    print("主机逻辑仿真：不采图、不运行模型、不驱动实物。输入 quit 退出。")
    while True:
        try:
            cmd = input("> ")
        except EOFError:
            break
        if cmd == "quit":
            break
        try:
            print(sim.execute(cmd))
        except ValueError as exc:
            print(exc)


if __name__ == "__main__":
    main()
