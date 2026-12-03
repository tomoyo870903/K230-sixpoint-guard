from image import Image

class Display:
    ST7701: int
    LAYER_VIDEO0: int
    LAYER_VIDEO1: int
    LAYER_OSD0: int
    @staticmethod
    def bind_layer(
        *,
        src: tuple[int, int, int],
        rect: tuple[int, int, int, int],
        pix_format: int,
        layer: int,
    ) -> None: ...
    @staticmethod
    def init(
        driver: int, *, width: int, height: int, osd_num: int, to_ide: bool
    ) -> None: ...
    @staticmethod
    def width() -> int: ...
    @staticmethod
    def height() -> int: ...
    @staticmethod
    def show_image(img: Image) -> None: ...
    @staticmethod
    def deinit() -> None: ...
