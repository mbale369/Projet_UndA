"""A pseudo serial port with the virtual CNC behind it. Everything received is kept."""
import os
import select
import threading
import time
import tty
from unda.virtual_cnc import VirtualCNC


class FakePort:
    def __init__(self, restart=True, cnc=None, speed=1, boot=0):
        """speed: virtual seconds per second. boot: seconds of a deaf board, like the loader of an Arduino."""
        self.speed, self.awake = speed, time.monotonic()+boot
        self.cnc = cnc or VirtualCNC(start=(3, -4, 10))
        if not restart:
            self.cnc.read()
        self.master, slave = os.openpty()
        tty.setraw(self.master)
        self.path = os.ttyname(slave)
        self.slave = slave
        self.got, self.on, self.mute, self.early = b'', True, False, False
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
                if time.monotonic() < self.awake:
                    self.early = True
                    continue
                self.cnc.write(data)
            now = time.monotonic()
            left, last = (now-last)*self.speed, now
            while left > 0:
                self.cnc.advance(min(left, .01))
                left -= .01
            if now < self.awake:
                continue
            out = self.cnc.read()
            if out and not self.mute:
                os.write(self.master, out)

    def unplug(self):
        """Both ends disappear, as with a real cable."""
        self.close()

    def close(self):
        if self.on:
            self.on = False
            self.thread.join()
            os.close(self.slave)
            os.close(self.master)
