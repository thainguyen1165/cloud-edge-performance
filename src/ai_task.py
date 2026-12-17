"""Mac dinh mo phong suy luan. Che do onnx dung mo hinh do nguoi dung cung cap."""
import time
from .dataset import asset_path


class AITask:
    def __init__(self, config):
        self.config = config
        self.mode = config.get("mode", "simulated")
        self.session = None
        if self.mode == "onnx":
            import onnxruntime as ort
            import numpy as np
            self.np = np
            options = ort.SessionOptions()
            options.intra_op_num_threads = config.get("intra_op_threads", 1)
            options.inter_op_num_threads = 1
            self.session = ort.InferenceSession(str(asset_path(config["model_path"])), sess_options=options,
                                               providers=["CPUExecutionProvider"])
            inputs = self.session.get_inputs()
            if len(inputs) != 1 or inputs[0].type != "tensor(float)":
                raise ValueError("Chi ho tro ONNX mot dau vao float32")
            self.input_name = inputs[0].name
            if config.get("input_shape") != [1, 1, 28, 28] or inputs[0].shape != [1, 1, 28, 28]:
                raise ValueError("Adapter MNIST can input [1,1,28,28]")
        elif self.mode != "simulated":
            raise ValueError("ai.mode phai la simulated hoac onnx")

    def run(self, payload):
        if self.mode == "simulated":
            time.sleep(self.config["processing_ms"] / 1000)
            return {"mode": "simulated", "prediction": None}
        shape = self.config["input_shape"]
        size = self.np.prod(shape)
        if len(payload) != size:
            raise ValueError("Payload MNIST phai dung 784 byte, khong them padding")
        # Payload la pixel uint8; chuyen ve [0, 1]. Can dieu chinh neu model khac.
        tensor = self.np.frombuffer(payload[:size], dtype=self.np.uint8)
        tensor = (tensor.astype(self.np.float32) / 255).reshape(shape)
        output = self.session.run(None, {self.input_name: tensor})[0]
        if output.shape != (1, 10) or not self.np.isfinite(output).all():
            raise ValueError("Dau ra model MNIST phai la logits huu han [1,10]")
        return {"mode": "onnx", "prediction": int(output.reshape(-1).argmax())}
