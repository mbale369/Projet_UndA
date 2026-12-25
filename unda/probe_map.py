"""Live 2.5D view of the probe grid. Display only, never a quality decision."""
from html import escape
from .core import shape

WIDTH, HEIGHT = 470, 340
LEFT, TOP, RUN, RISE, LEAN = 34, 26, 352, 214, 50   # Plate face, in pixels.
LIMIT = (48, 32)


class ProbeMap:
    def __init__(self):
        self.settings = None
        self.reset()

    def load(self, settings):
        self.settings = settings
        self.reset()

    def reset(self):
        self.measured, self.suspects, self.last = set(), set(), None

    def node(self, x, y):
        s, (nx, ny) = self.settings, shape(self.settings)
        def index(axis, value, n):
            # The last interval may be shorter than the step.
            if abs(value-s['max'+axis]) < .01:
                return n-1
            return max(0, min(n-1, round((value-s['min'+axis])/s['stepResolution'])))
        return index('X', x, nx), index('Y', y, ny)

    def measure(self, x, y, count):
        if count == 1:
            self.reset()
        self.last = self.node(x, y)
        self.measured.add(self.last)

    def flag(self, nodes):
        self.last = None
        self.suspects = {self.node(x, y) for x, y in nodes}

    def svg(self, t, words, scale=1):
        """t: style tokens. words: pending, measured, suspect."""
        def at(u, v, drop=0):
            return LEFT+RUN*u+LEAN*v, TOP+RISE*(1-v)+drop
        def poly(points, extra):
            return '<polygon points="'+' '.join(f'{x:.1f},{y:.1f}' for x, y in points)+f'" {extra}/>'
        corners = [at(0, 0), at(1, 0), at(1, 1), at(0, 1)]
        pad = [(-15, 12), (9, 12), (15, -12), (-9, -12)]
        a, b, c, d = [(x+dx, y+dy) for (x, y), (dx, dy) in zip(corners, pad)]
        down = lambda p: (p[0], p[1]+9)
        out = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH*scale:.0f}" height="{HEIGHT*scale:.0f}" viewBox="0 0 {WIDTH} {HEIGHT}">',
               f'<defs><linearGradient id="p" x2=".7" y2="1"><stop stop-color="{t["strong"]}" stop-opacity=".16"/>'
               f'<stop offset=".45" stop-color="{t["plate"]}" stop-opacity=".12"/>'
               f'<stop offset="1" stop-color="{t["plate"]}" stop-opacity=".24"/></linearGradient></defs>',
               f'<ellipse cx="{(a[0]+b[0])/2:.0f}" cy="{a[1]+18:.0f}" rx="{RUN*.52:.0f}" ry="6" fill="{t["shade"]}" opacity=".22"/>']
        line = f'stroke="{t["titanium"]}" stroke-linejoin="round"'
        out += [poly([a, b, down(b), down(a)], f'fill="{t["plate"]}" fill-opacity=".34" {line}'),
                poly([b, c, down(c), down(b)], f'fill="{t["plate"]}" fill-opacity=".2" {line}'),
                poly([a, b, c, d], f'fill="url(#p)" {line} stroke-width="1.4"')]
        text = lambda x, y, s, anchor='start', color='muted': (
            f'<text x="{x:.0f}" y="{y:.0f}" font-family="sans-serif" font-size="12" text-anchor="{anchor}" fill="{t[color]}">{escape(s)}</text>')
        def mark(kind, x, y, r):
            if kind == 'suspect':
                k = max(r, 4)*1.25
                return (f'<path d="M{x-k:.1f} {y-k:.1f}L{x+k:.1f} {y+k:.1f}M{x+k:.1f} {y-k:.1f}L{x-k:.1f} {y+k:.1f}" '
                        f'stroke="{t["bad"]}" stroke-width="{max(1.8, r*.55):.1f}" stroke-linecap="round"/>')
            paint = f'fill="{t["ok"]}"' if kind == 'measured' else f'fill="none" stroke="{t["titanium"]}" stroke-width="1.3"'
            return f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r:.1f}" {paint}/>'
        if self.settings:
            nx, ny = shape(self.settings)
            fits = nx <= LIMIT[0] and ny <= LIMIT[1]
            cols, rows = (nx, ny) if fits else (min(nx, LIMIT[0]), min(ny, LIMIT[1]))
            r = max(1.2, min(5.2, RUN/(cols-1)*.2, RISE/(rows-1)*.25))
            for j in range(rows):
                for i in range(cols):
                    x, y = at(i/(cols-1), j/(rows-1))
                    kind = 'pending'
                    if fits and (i, j) in self.suspects:
                        kind = 'suspect'
                    elif fits and (i, j) in self.measured:
                        kind = 'measured'
                    out.append(mark(kind, x, y, r))
            if fits and self.last:
                x, y = at(self.last[0]/(nx-1), self.last[1]/(ny-1))
                out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="{r+4.5:.1f}" fill="none" stroke="{t["action"]}" stroke-width="2.4"/>')
            s = self.settings
            out += [text(a[0], a[1]+27, f'X {s["minX"]:g}'), text(b[0], b[1]+27, f'X {s["maxX"]:g} mm', 'end'),
                    text(c[0], c[1]-5, f'Y {s["maxY"]:g} mm', 'end'), text(b[0]+7, b[1]-2, f'Y {s["minY"]:g}')]
            x = 22
            for kind, word in zip(('pending', 'measured', 'suspect'), words):
                out += [mark(kind, x, HEIGHT-22, 4.4), text(x+11, HEIGHT-18, word)]
                x += 34+len(word)*7
        else:
            for j in range(6):
                for i in range(9):
                    out.append(f'<g opacity=".45">{mark("pending", *at(i/8, j/5), 4.4)}</g>')
        return ''.join(out)+'</svg>'
