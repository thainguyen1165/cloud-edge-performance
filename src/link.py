"""Lien ket full-duplex, store-and-forward o CAP THONG DIEP ung dung.

Moi chieu co hang doi dung chung giua cac client. Serialization va propagation
tach rieng: nhieu thong diep co the dang lan truyen cung luc.
"""
import queue
import threading
import time
from .timing import wait_until_ns


class Direction:
    def __init__(self, config, direction, stop, log):
        self.config, self.direction, self.stop, self.log = config, direction, stop, log
        self.pending = queue.Queue(maxsize=config.get("queue_frames", 64))
        self.inflight = queue.Queue()
        self.threads = [threading.Thread(target=fn, daemon=True)
                        for fn in (self.transmit, self.deliver)]
        for thread in self.threads:
            thread.start()

    def submit(self, sock, frame, header):
        item = (time.perf_counter_ns(), sock, frame, header)
        while not self.stop.is_set():
            try:
                self.pending.put(item, timeout=.1)
                return
            except queue.Full:
                pass

    def transmit(self):
        while not self.stop.is_set():
            try:
                entered, sock, frame, header = self.pending.get(timeout=.1)
            except queue.Empty:
                continue
            started = time.perf_counter_ns()
            duration = len(frame) * 8 / (self.config["bandwidth_mbps"] * 1e6)
            if wait_until_ns(started + int(duration*1e9), self.stop):
                break
            finished = time.perf_counter_ns()
            ready = finished + int(self.config["latency_ms"] * 1e6)
            row = dict(link=self.config["name"], direction=self.direction,
                       id=header["id"], kind=header["kind"], phase=header["phase"],
                       frame_bytes=len(frame), queue_ms=(started-entered)/1e6,
                       tx_start_ns=started, tx_end_ns=finished,
                       serialization_ms=(finished-started)/1e6,
                       target_serialization_ms=duration*1000,
                       configured_mbps=self.config["bandwidth_mbps"])
            self.inflight.put((ready, sock, frame, row))

    def deliver(self):
        while not self.stop.is_set():
            try:
                ready, sock, frame, row = self.inflight.get(timeout=.1)
            except queue.Empty:
                continue
            if wait_until_ns(ready, self.stop):
                break
            try:
                sock.sendall(frame)
                row["status"] = "ok"
            except OSError as exc:
                row.update(status="error", error=str(exc))
            row["delivered_ns"] = time.perf_counter_ns()
            self.log.add(**row)

    def close(self):
        for thread in self.threads:
            thread.join(timeout=1)
