from libs.M4Array import Array, NumpyModule, RuntimeModule

np: NumpyModule
nn: RuntimeModule

class OCRRecognitionApp:
    def __init__(
        self,
        mode: str,
        kmodel_path: str,
        model_input_size: list[int],
        ocr_dict: dict[int, str],
        rgb888p_size: list[int],
        display_size: list[int],
        debug_mode: int,
    ) -> None: ...
    def config_preprocess(self, input_image_size: list[int]) -> None: ...
    def run(self, img: Array) -> dict[str, object]: ...
    def deinit(self) -> None: ...
