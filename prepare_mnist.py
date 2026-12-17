"""Xuat CNN goc sang ONNX, copy MNIST test va kiem tra tinh tuong duong."""
import argparse
import hashlib
import json
import shutil
import sys
from pathlib import Path

ROOT = Path(__file__).resolve().parent


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--lab", required=True, type=Path)
    parser.add_argument("--torch-site-packages", type=Path)
    args = parser.parse_args()
    if args.torch_site_packages:
        sys.path.append(str(args.torch_site_packages))
    import numpy as np
    import onnx
    import onnxruntime as ort
    import torch
    from src.mnist_model import MNISTCNN
    from src.dataset import load_mnist

    torch.set_num_threads(1)
    checkpoint = args.lab/"checkpoints/baseline_cnn.pt"
    model = MNISTCNN()
    model.load_state_dict(torch.load(checkpoint, map_location="cpu", weights_only=True))
    model.eval()
    model_path = ROOT/"models/mnist_cnn.onnx"
    model_path.parent.mkdir(exist_ok=True)
    torch.onnx.export(model, torch.zeros(1, 1, 28, 28), str(model_path),
                      input_names=["image"], output_names=["logits"],
                      opset_version=17, dynamo=False)
    onnx.checker.check_model(onnx.load(str(model_path)))
    data_folder = ROOT/"data/mnist"
    data_folder.mkdir(parents=True, exist_ok=True)
    for name in ("t10k-images-idx3-ubyte", "t10k-labels-idx1-ubyte"):
        shutil.copy2(args.lab/"data/MNIST/raw"/name, data_folder/name)
    images, labels = load_mnist("data/mnist/t10k-images-idx3-ubyte", "data/mnist/t10k-labels-idx1-ubyte")
    options = ort.SessionOptions()
    options.intra_op_num_threads = 1
    options.inter_op_num_threads = 1
    session = ort.InferenceSession(str(model_path), sess_options=options, providers=["CPUExecutionProvider"])
    correct = 0
    max_error = 0.0
    prediction_matches = 0
    for index, label in enumerate(labels):
        tensor = (np.frombuffer(images[index*784:(index+1)*784], dtype=np.uint8)
                  .astype(np.float32)/255).reshape(1, 1, 28, 28)
        logits = session.run(None, {"image": tensor})[0]
        correct += int(logits.argmax() == label)
        if index < 128:
            with torch.inference_mode():
                reference = model(torch.from_numpy(tensor)).numpy()
            np.testing.assert_allclose(logits, reference, rtol=1e-4, atol=1e-4)
            max_error = max(max_error, float(np.abs(logits-reference).max()))
            prediction_matches += int(logits.argmax() == reference.argmax())
    manifest = {"source_checkpoint": str(checkpoint),
                "checkpoint_sha256": hashlib.sha256(checkpoint.read_bytes()).hexdigest(),
                "onnx_sha256": hashlib.sha256(model_path.read_bytes()).hexdigest(),
                "preprocessing": "uint8 / 255; shape [1,1,28,28]; no mean/std normalization",
                "evaluation": {"dataset": "MNIST test", "samples": len(labels), "correct": correct,
                               "accuracy_percent": correct/len(labels)*100},
                "export_parity": {"samples": 128, "prediction_matches": prediction_matches,
                                  "max_absolute_logit_error": max_error},
                "versions": {"torch": torch.__version__, "onnx": onnx.__version__,
                             "onnxruntime": ort.__version__, "numpy": np.__version__}}
    (ROOT/"models/manifest.json").write_text(json.dumps(manifest, indent=2), encoding="utf-8")
    print(json.dumps(manifest, indent=2))


if __name__ == "__main__":
    main()
