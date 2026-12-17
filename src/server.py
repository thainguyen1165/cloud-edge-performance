import hashlib
import socket
import threading
import time
from .ai_task import AITask
from .protocol import encode, receive


class TCPService:
    def __init__(self, stop):
        self.stop = stop
        self.listener = socket.socket()
        self.listener.bind(("127.0.0.1", 0))
        self.listener.listen(128)
        self.listener.settimeout(.2)
        self.address = self.listener.getsockname()
        self.connections = []
        self.threads = []

    def start(self):
        self.spawn(self.accept)
        return self

    def spawn(self, target, *args):
        thread = threading.Thread(target=target, args=args, daemon=True)
        self.threads.append(thread)
        thread.start()
        return thread

    def accept(self):
        while not self.stop.is_set():
            try:
                sock, _ = self.listener.accept()
                sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
                sock.settimeout(30)
                self.connections.append(sock)
                self.spawn(self.handle, sock)
            except socket.timeout:
                continue
            except OSError:
                break

    def close(self):
        self.listener.close()
        for sock in self.connections:
            try:
                sock.shutdown(socket.SHUT_RDWR)
            except OSError:
                pass
            sock.close()
        for thread in self.threads:
            thread.join(timeout=1)


class Server(TCPService):
    def __init__(self, stop, ai_config, server_log):
        self.ai = AITask(ai_config)
        super().__init__(stop)
        self.slots = threading.Semaphore(ai_config.get("workers", 1))
        self.log = server_log

    def handle(self, sock):
        try:
            while not self.stop.is_set():
                header, payload = receive(sock)
                received = time.perf_counter_ns()
                kind = header["kind"]
                if kind not in ("probe", "bulk", "ai"):
                    raise ValueError("Loai request khong hop le")
                sha = hashlib.sha256(payload).hexdigest()
                result, queued_ms, process_ms = {}, 0, 0
                if kind == "ai":
                    with self.slots:
                        started = time.perf_counter_ns()
                        queued_ms = (started - received) / 1e6
                        result = self.ai.run(payload)
                        process_ms = (time.perf_counter_ns() - started) / 1e6
                self.log.add(id=header["id"], kind=kind, phase=header["phase"],
                             receiver_ns=received, payload_bytes=len(payload),
                             server_queue_ms=queued_ms, processing_ms=process_ms,
                             sample_index=header.get("sample_index"), **result)
                response = {"id": header["id"], "kind": kind, "phase": header["phase"],
                            "sha256": sha, "received_bytes": len(payload),
                            "receiver_ns": received, "server_queue_ms": queued_ms,
                            "processing_ms": process_ms, **result}
                # Echo dung payload cho probe, bulk va AI chi tra ACK/ket qua gon.
                sock.sendall(encode(response, payload if kind == "probe" else b""))
        except (OSError, EOFError, ValueError, KeyError) as exc:
            if not isinstance(exc, EOFError) and not self.stop.is_set():
                self.log.add(kind="error", error=str(exc))
        finally:
            sock.close()
