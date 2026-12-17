"""Doc MNIST IDX truc tiep, khong can torchvision hoac tai lai du lieu."""
import hashlib
import struct
from functools import lru_cache
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]


def asset_path(value):
    path = Path(value)
    return path if path.is_absolute() else ROOT / path


@lru_cache(maxsize=4)
def load_mnist(images_path, labels_path):
    images = asset_path(images_path).read_bytes()
    labels = asset_path(labels_path).read_bytes()
    if len(images) < 16 or len(labels) < 8:
        raise ValueError("IDX bi cat ngan")
    magic, count, rows, columns = struct.unpack(">IIII", images[:16])
    label_magic, label_count = struct.unpack(">II", labels[:8])
    if (magic, label_magic, rows, columns) != (2051, 2049, 28, 28):
        raise ValueError("Can anh MNIST uint8 28x28 va labels IDX")
    if count != label_count or len(images) != 16+count*784 or len(labels) != 8+count:
        raise ValueError("Kich thuoc IDX hoac so nhan khong khop")
    if any(label > 9 for label in labels[8:]):
        raise ValueError("Nhan MNIST phai nam trong 0..9")
    return images[16:], labels[8:]


def samples(config, client_id, phase, kind):
    work = config["workload"]
    count = work["warmup_requests"] if phase == "warmup" else work["requests"]
    data = config.get("dataset", {})
    if kind == "ai" and data.get("source") == "mnist":
        images, labels = load_mnist(data["images_path"], data["labels_path"])
        offset = data.get("start_index", 0)
        if phase == "measure":
            offset += work["warmup_requests"]*work["clients"]
        indices = [offset+i*work["clients"]+client_id for i in range(count)]
        if indices and (min(indices) < 0 or max(indices) >= len(labels)):
            raise ValueError("Khong du anh MNIST cho warmup + measure; giam requests/clients")
        payloads = [(images[i*784:(i+1)*784], i, labels[i]) for i in indices]
    else:
        size = 32 if kind == "probe" else work["payload_bytes"]
        payload = (bytes(range(256))*((size+255)//256))[:size]
        payloads = [(payload, None, None)]*count
    return [(payload, hashlib.sha256(payload).hexdigest(), index, label)
            for payload, index, label in payloads]
