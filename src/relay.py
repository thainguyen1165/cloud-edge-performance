from .link import Direction
from .protocol import connect, encode, receive
from .server import TCPService


class Relay(TCPService):
    def __init__(self, stop, target, config, log):
        super().__init__(stop)
        self.target = target
        self.up = Direction(config, "up", stop, log)
        self.down = Direction(config, "down", stop, log)

    def pump(self, source, destination, direction):
        try:
            while not self.stop.is_set():
                header, payload = receive(source)
                direction.submit(destination, encode(header, payload), header)
        except (OSError, EOFError, ValueError, KeyError):
            pass

    def handle(self, incoming):
        try:
            outgoing = connect(self.target, timeout=30)
            self.connections.append(outgoing)
            self.spawn(self.pump, outgoing, incoming, self.down)
            self.pump(incoming, outgoing, self.up)
        except OSError:
            incoming.close()

    def close(self):
        super().close()
        self.up.close()
        self.down.close()
