"""TCP la luong byte: phai doc du header va payload, khong dua vao mot recv()."""
import json
import socket
import struct

MAX_PAYLOAD = 16 * 1024 * 1024
MAX_HEADER = 64 * 1024


def recv_exact(sock, size):
    data = bytearray()
    while len(data) < size:
        part = sock.recv(min(size - len(data), 65536))
        if not part:
            raise EOFError("Ket noi dong truoc khi nhan du thong diep")
        data.extend(part)
    return bytes(data)


def encode(header, payload=b""):
    if len(payload) > MAX_PAYLOAD:
        raise ValueError("Payload vuot 16 MiB")
    header = dict(header, payload_bytes=len(payload))
    raw = json.dumps(header, separators=(",", ":"), allow_nan=False).encode()
    if len(raw) > MAX_HEADER:
        raise ValueError("Header qua lon")
    return struct.pack("!I", len(raw)) + raw + payload


def receive(sock):
    size = struct.unpack("!I", recv_exact(sock, 4))[0]
    if not 0 < size <= MAX_HEADER:
        raise ValueError("Do dai header khong hop le")
    header = json.loads(recv_exact(sock, size))
    size = header.get("payload_bytes")
    if type(size) is not int or not 0 <= size <= MAX_PAYLOAD:
        raise ValueError("Do dai payload khong hop le")
    return header, recv_exact(sock, size)


def connect(address, timeout=10):
    sock = socket.create_connection(address, timeout=timeout)
    sock.setsockopt(socket.IPPROTO_TCP, socket.TCP_NODELAY, 1)
    return sock
