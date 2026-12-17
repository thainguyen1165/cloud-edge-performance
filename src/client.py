import hashlib
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from .protocol import connect, encode, receive
from .timing import wait_until_ns
from .dataset import samples


def run_client(address, config, client_id, phase, kind, log):
    workload = config["workload"]
    count = workload["warmup_requests"] if phase == "warmup" else workload["requests"]
    prepared = samples(config, client_id, phase, kind)
    size = len(prepared[0][0]) if prepared else 0
    window = 1 if kind == "probe" else workload["window"]
    rate = workload.get("rate_rps", 0) if kind == "ai" else 0
    timeout = workload["timeout_s"]
    try:
        sock = connect(address, timeout)
    except OSError as exc:
        for index in range(count):
            log.add(id=f"{phase}-{client_id}-{index}", client=client_id, phase=phase,
                    kind=kind, status="not_sent", error=str(exc),
                    payload_bytes=size, deadline_met=0)
        return
    slots = threading.Semaphore(window)
    pending, lock = {}, threading.Lock()
    failed, sender_done = threading.Event(), threading.Event()
    start = time.perf_counter_ns()

    def send():
        try:
            for index in range(count):
                payload, digest, sample_index, label = prepared[index]
                if rate:
                    scheduled = start + int(index / rate * 1e9)
                    if wait_until_ns(scheduled, failed):
                        break
                else:
                    scheduled = None
                while not slots.acquire(timeout=.1):
                    if failed.is_set():
                        return
                if failed.is_set():
                    return
                identifier = f"{phase}-{client_id}-{index}"
                sent = time.perf_counter_ns()
                with lock:
                    pending[identifier] = (sent, scheduled or sent, index)
                sock.sendall(encode({"id": identifier, "kind": kind,
                                     "phase": phase, "sample_index": sample_index}, payload))
        except OSError:
            failed.set()
            try:
                sock.shutdown(2)
            except OSError:
                pass
        finally:
            sender_done.set()

    sender = threading.Thread(target=send, daemon=True)
    sender.start()
    completed = 0
    try:
        while completed < count:
            header, echoed = receive(sock)
            ended = time.perf_counter_ns()
            with lock:
                sent, scheduled, index = pending.pop(header["id"])
            payload, digest, sample_index, label = prepared[index]
            valid = (header["sha256"] == digest and header["received_bytes"] == size
                     and (kind != "probe" or echoed == payload))
            elapsed = (ended-sent)/1e6
            total = (ended-scheduled)/1e6
            log.add(id=header["id"], client=client_id, phase=phase, kind=kind,
                    status="ok" if valid else "integrity_error", payload_bytes=size,
                    sent_ns=sent, received_ns=ended, receiver_ns=header["receiver_ns"],
                    latency_ms=elapsed, scheduled_latency_ms=total,
                    generator_wait_ms=(sent-scheduled)/1e6,
                    server_queue_ms=header["server_queue_ms"],
                    processing_ms=header["processing_ms"],
                    sample_index=sample_index, true_label=label,
                    prediction=header.get("prediction"), ai_mode=header.get("mode"),
                    correct=int(valid and header.get("prediction") == label) if label is not None else None,
                    deadline_met=int(valid and total <= workload["deadline_ms"]))
            slots.release()
            completed += 1
    except (OSError, EOFError, ValueError, KeyError) as exc:
        failed.set()
        error = str(exc)
    else:
        error = "sender_failed"
    finally:
        failed.set()
        try:
            sock.shutdown(2)
        except OSError:
            pass
        sock.close()
        sender.join(timeout=timeout+1)
        # Moi request du kien deu co dong, ke ca request chua gui do loi ket noi.
        known = {r["id"] for r in log.rows if r.get("client") == client_id and r["phase"] == phase}
        for index in range(count):
            identifier = f"{phase}-{client_id}-{index}"
            if identifier not in known:
                item = pending.get(identifier)
                log.add(id=identifier, client=client_id, phase=phase, kind=kind,
                        status="failed" if item else "not_sent", error=error,
                        sent_ns=item[0] if item else None,
                        payload_bytes=size, deadline_met=0)


def run_clients(address, config, phase, kind, log):
    with ThreadPoolExecutor(max_workers=config["workload"]["clients"]) as pool:
        futures = [pool.submit(run_client, address, config, i, phase, kind, log)
                   for i in range(config["workload"]["clients"])]
        for future in futures:
            future.result()
