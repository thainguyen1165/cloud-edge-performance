import copy
import json
from pathlib import Path
import socket
import struct
import tempfile
import threading
import unittest
from run import ROOT, run, validate
from src.metrics import bootstrap_mean_ci, describe
from src.protocol import encode, receive


class ProtocolTests(unittest.TestCase):
    def test_fragmented_and_consecutive_frames(self):
        left, right = socket.socketpair()
        payload = bytes(range(256))*100
        raw = encode({"id": "one"}, payload)+encode({"id": "two"}, b"abc")
        def send():
            with left:
                for index in range(0, len(raw), 7):
                    left.sendall(raw[index:index+7])
        thread = threading.Thread(target=send)
        thread.start()
        with right:
            first, data = receive(right)
            second, tail = receive(right)
        thread.join()
        self.assertEqual((first["id"], data), ("one", payload))
        self.assertEqual((second["id"], tail), ("two", b"abc"))

    def test_invalid_length(self):
        left, right = socket.socketpair()
        with left, right:
            left.sendall(struct.pack("!I", 999999))
            with self.assertRaises(ValueError):
                receive(right)

    def test_truncated_frame(self):
        left, right = socket.socketpair()
        left.sendall(b"\x00\x00")
        left.close()
        with right, self.assertRaises(EOFError):
            receive(right)

    def test_statistics_and_validation(self):
        self.assertEqual(describe([1, 2, 3])["mean"], 2)
        self.assertIsNone(bootstrap_mean_ci([1, 2]))
        config = json.loads((ROOT/"configs/edge.json").read_text())
        config["links"][0]["bandwidth_mbps"] = 0
        with self.assertRaises(ValueError):
            validate(config)


class ExperimentTests(unittest.TestCase):
    def setUp(self):
        self.temp = tempfile.TemporaryDirectory()
        self.config = json.loads((ROOT/"configs/edge.json").read_text())
        self.config["workload"].update(requests=12, warmup_requests=2, payload_bytes=16384)
        self.counter = 0

    def tearDown(self):
        self.temp.cleanup()

    def execute(self, config, kind):
        self.counter += 1
        folder = Path(self.temp.name)/str(self.counter)
        result = run(config, kind, folder)
        self.assertEqual(result["failed"], 0)
        self.assertEqual(result["attempted"], config["workload"]["requests"]*config["workload"]["clients"])
        return result

    def test_latency_changes_rtt(self):
        fast = self.execute(self.config, "probe")
        cfg = copy.deepcopy(self.config)
        cfg["links"][0]["latency_ms"] = 15
        slow = self.execute(cfg, "probe")
        self.assertGreater(slow["latency_ms"]["mean"]-fast["latency_ms"]["mean"], 15)

    def test_bandwidth_and_shared_clients(self):
        cfg = copy.deepcopy(self.config)
        cfg["workload"].update(clients=2, requests=16)
        cfg["links"][0]["bandwidth_mbps"] = 2
        slow = self.execute(cfg, "bulk")
        self.assertLessEqual(slow["receiver_goodput_mbps"], 2.05)
        self.assertEqual(slow["bottleneck_candidate"], "access")
        cfg["links"][0]["bandwidth_mbps"] = 8
        fast = self.execute(cfg, "bulk")
        self.assertGreater(fast["receiver_goodput_mbps"], slow["receiver_goodput_mbps"]*1.8)

    def test_ai_deadline_and_processing(self):
        cfg = copy.deepcopy(self.config)
        cfg["workload"].update(deadline_ms=1, clients=2, requests=4)
        cfg["ai"]["processing_ms"] = 10
        result = self.execute(cfg, "ai")
        self.assertEqual(result["deadline_success_percent"], 0)
        self.assertGreater(result["latency_ms"]["mean"], 10)

    def test_timeout_is_not_success(self):
        cfg = copy.deepcopy(self.config)
        cfg["workload"].update(timeout_s=.02, warmup_requests=0, requests=3)
        cfg["links"][0]["latency_ms"] = 100
        result = run(cfg, "ai", Path(self.temp.name)/"timeout")
        self.assertEqual(result["attempted"], 3)
        self.assertEqual(result["successful"], 0)
        self.assertEqual(result["deadline_success_percent"], 0)


if __name__ == "__main__":
    unittest.main()
