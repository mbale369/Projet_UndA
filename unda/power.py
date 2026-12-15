"""Read-only Linux power telemetry. Never infer machine state from laptop state."""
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
        return (self.percent is not None and self.percent < LIMIT and
                (self.state == 'Discharging' or self.ac is False or
                 (self.ac is None and self.state != 'Charging')))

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
        elif kind in ('Mains','USB','USB_C','USB_PD'):
            online = field(path,'online')
            if online in ('0','1'):
                lines.append(online == '1')
    # Show the weakest pack, including discharge under an undersized charger.
    pct,state = min(batteries,default=(None,'Unknown'))
    if any(s == 'Discharging' for _,s in batteries):
        state = 'Discharging'
    return Supply(pct,state,any(lines) if lines else None)
