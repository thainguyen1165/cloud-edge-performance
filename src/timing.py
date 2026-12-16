"""Dung sleep high-resolution thay vi Event.wait cho khoang tre rat ngan tren Windows."""
import time


def wait_until_ns(deadline, stop):
    while not stop.is_set():
        remaining = (deadline - time.perf_counter_ns()) / 1e9
        if remaining <= 0:
            return False
        time.sleep(min(remaining, .05))
    return True
