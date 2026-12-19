import copy
import importlib.util
import json
from pathlib import Path
import tempfile
import unittest
from src.dataset import samples, load_mnist
from run import ROOT, run

AVAILABLE = (ROOT/"models/mnist_cnn.onnx").exists() and importlib.util.find_spec("onnxruntime") is not None


@unittest.skipUnless(AVAILABLE, "Can model MNIST va onnxruntime")
class MNISTTests(unittest.TestCase):
    def setUp(self):
        self.config = json.loads((ROOT/"configs/edge_mnist.json").read_text())

    def test_selection_and_preprocessing(self):
        from src.ai_task import AITask
        cfg = self.config
        cfg["workload"].update(clients=2, requests=3, warmup_requests=2)
        first = samples(cfg, 0, "measure", "ai")
        second = samples(cfg, 1, "measure", "ai")
        self.assertEqual([r[2] for r in first], [4, 6, 8])
        self.assertEqual([r[2] for r in second], [5, 7, 9])
        self.assertTrue(all(len(r[0]) == 784 for r in first+second))
        task = AITask(cfg["ai"])
        image = samples(cfg, 0, "warmup", "ai")[0]
        self.assertEqual(task.run(image[0])["prediction"], 7)
        with self.assertRaises(ValueError):
            task.run(image[0]+b"padding")

    def test_network_predictions_equal_local_inference(self):
        from src.ai_task import AITask
        import csv
        cfg = self.config
        cfg["workload"].update(clients=2, requests=4, warmup_requests=1)
        task = AITask(cfg["ai"])
        with tempfile.TemporaryDirectory() as temp:
            folder = Path(temp)/"run"
            result = run(cfg, "ai", folder)
            self.assertEqual(result["successful"], 8)
            self.assertEqual(result["labelled_successful"], 8)
            with (folder/"requests.csv").open(encoding="utf-8-sig") as stream:
                rows = list(csv.DictReader(stream))
            for client in range(2):
                expected = {r[2]: task.run(r[0])["prediction"] for r in samples(cfg, client, "measure", "ai")}
                for row in rows:
                    if row["phase"] == "measure" and int(row["client"]) == client:
                        self.assertEqual(int(row["prediction"]), expected[int(row["sample_index"])])


if __name__ == "__main__":
    unittest.main()
