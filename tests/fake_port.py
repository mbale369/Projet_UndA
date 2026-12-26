"""A pseudo serial port with the virtual CNC behind it. Everything received is kept."""
import os
import select
import threading
import time
import tty
from unda.virtual_cnc import VirtualCNC


class FakePort:
    def __init__(self, restart=True, cnc=None):
        self.cnc = cnc or VirtualCNC(start=(3, -4, 10))
        if not restart:
            self.cnc.read()
        self.master, slave = os.openpty()
        tty.setraw(self.master)
        self.path = os.ttyname(slave)
        self.slave = slave
        self.got, self.on, self.mute = b'', True, False
        self.thread = threading.Thread(target=self.run, daemon=True)
        self.thread.start()

    def run(self):
        last = time.monotonic()
        while self.on:
            if select.select([self.master], [], [], .01)[0]:
                try:
                    data = os.read(self.master, 999)
                except OSError:
                    continue
                self.got += data
                self.cnc.write(data)
            now = time.monotonic()
            self.cnc.advance(now-last)
            last = now
            out = self.cnc.read()
            if out and not self.mute:
                os.write(self.master, out)

    def close(self):
        if self.on:
            self.on = False
            self.thread.join()
            os.close(self.slave)
            os.close(self.master)
