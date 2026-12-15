"""Read-only Linux power telemetry. Never infer machine state from laptop state."""
import time
from pathlib import Path
from dataclasses import dataclass

LIMIT = 60

def field(path, name):
    try:
        return (path/name).read_text().strip()
    except OSError:
        return ''

@dataclass(frozen=True)
class Supply:
    percent: int | None
    state: str
    ac: bool | None

    @property
    def low(self):
        return (self.ac is False and self.state == 'Discharging'
                and self.percent is not None and 0 <= self.percent < LIMIT)


class LowBattery:
    """Confirm consecutive readings. UI refreshes must not advance the timer."""
    def __init__(self):
        self.since = None

    def update(self, supply):
        if not supply.low:
            self.since = None
            return False
        now = time.monotonic()
        if self.since is None:
            self.since = now
        return now - self.since >= 5


def inspect(root=Path('/sys/class/power_supply')):
    batteries, lines = [], []
    for path in root.glob('*'):
        kind = field(path,'type')
        if field(path,'scope') == 'Device':
            continue
        if kind == 'Battery' and field(path,'present') != '0':
            value = field(path,'capacity')
            if value.isdecimal() and 0 <= int(value) <= 100:
                batteries.append((int(value),field(path,'status')))
        elif kind == 'Mains' or kind.startswith('USB') or kind in ('Wireless','UPS'):
            online = field(path,'online')
            lines.append(online == '1' if online in ('0','1') else None)
    # Show the weakest pack, including discharge under an undersized charger.
    pct,state = min(batteries,default=(None,'Unknown'))
    if any(s == 'Discharging' for _,s in batteries):
        state = 'Discharging'
    ac = True if any(lines) else (False if lines and None not in lines else None)
    return Supply(pct,state,ac)
