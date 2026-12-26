"""2.5D view of the height map and of the engraving depth. Display only.

Heights are measured values, enlarged: the factor is written on the picture. Jade is
a measured surface, stronger when higher. Amber is the probe and the asked depth.
"""
from html import escape
from .toolpath import BOTTOM, FLAT, HEIGHT, LEAN, LEFT, WIDE, WIDTH, SURFACE

BIG = 70.0         # Pixels given to the difference between the lowest and highest points.
BANDS = 4


def between(low, high, value):
    return min(1.0, max(0.0, (value-low)/(high-low))) if high > low else .5


class Relief:
    def __init__(self, order):
        self.order = order
        self.xs = sorted({x for x, _ in order})
        self.ys = sorted({y for _, y in order})
        w, h = self.xs[-1]-self.xs[0], self.ys[-1]-self.ys[0]
        self.k = min((WIDE-20)/(w+LEAN*h), 200/(FLAT*h))
        self.left = LEFT+10+(WIDE-20-self.k*(w+LEAN*h))/2
        self.low = self.high = 0.0
        self.zoom = 0.0

    def fit(self, points):
        """Same scale until a point leaves it, so that the relief does not breathe."""
        if points:
            self.low, self.high = min(points.values()), max(points.values())
            self.zoom = BIG/max(self.high-self.low, .1)

    def at(self, x, y, z=None):
        v = y-self.ys[0]
        lift = 0 if z is None else (z-self.low)*self.zoom+12
        return self.left+self.k*(x-self.xs[0]+LEAN*v), BOTTOM-14-self.k*FLAT*v-lift

    def surface(self, points, x, y):
        """Between the four nodes around, None outside the finished map."""
        def cell(values, value):
            value = min(max(value, values[0]), values[-1])
            for a, b in zip(values, values[1:]):
                if value <= b:
                    return a, b, (value-a)/(b-a)
        x0, x1, u = cell(self.xs, x)
        y0, y1, v = cell(self.ys, y)
        try:
            return ((points[x0, y0]*(1-u)+points[x1, y0]*u)*(1-v)+(points[x0, y1]*(1-u)+points[x1, y1]*u)*v)
        except KeyError:
            return None

    @staticmethod
    def _open(scale, defs=''):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH*scale:.0f}" height="{HEIGHT*scale:.0f}" '
                f'viewBox="0 0 {WIDTH} {HEIGHT}"><defs>{defs}</defs>')

    @staticmethod
    def _text(t, x, y, s, anchor='start', colour='muted'):
        return (f'<text x="{x:.0f}" y="{y:.0f}" font-family="sans-serif" font-size="13" text-anchor="{anchor}" '
                f'fill="{t[colour]}">{escape(s)}</text>')

    def ground(self, t, points, doubtful, again, words, scale=1, faint=False):
        """Glass plate, pending nodes, measured surface. words: pending, measured, again, doubtful, height."""
        self.fit(points)
        corners = [self.at(x, y) for x, y in ((self.xs[0], self.ys[0]), (self.xs[-1], self.ys[0]),
                                              (self.xs[-1], self.ys[-1]), (self.xs[0], self.ys[-1]))]
        poly = lambda pts, extra: '<polygon points="'+' '.join(f'{x:.1f},{y:.1f}' for x, y in pts)+f'" {extra}/>'
        a, b, c, d = corners
        down = lambda p: (p[0], p[1]+10)
        edge = f'stroke="{t["titanium"]}" stroke-linejoin="round"'
        out = [self._open(scale, f'<linearGradient id="p" x2=".7" y2="1"><stop stop-color="{t["strong"]}" stop-opacity=".15"/>'
                          f'<stop offset="1" stop-color="{t["plate"]}" stop-opacity=".2"/></linearGradient>'),
               f'<ellipse cx="{(a[0]+b[0])/2:.0f}" cy="{a[1]+19:.0f}" rx="{(b[0]-a[0])*.52:.0f}" ry="7" fill="{t["shade"]}" opacity=".25"/>',
               poly([a, b, down(b), down(a)], f'fill="{t["plate"]}" fill-opacity=".34" {edge}'),
               poly([b, c, down(c), down(b)], f'fill="{t["plate"]}" fill-opacity=".2" {edge}'),
               poly(corners, f'fill="url(#p)" {edge} stroke-width="1.2"')]
        # From the back to the front, so that a near bump hides what is behind it.
        for y0, y1 in reversed(list(zip(self.ys, self.ys[1:]))):
            for x0, x1 in zip(self.xs, self.xs[1:]):
                nodes = ((x0, y0), (x1, y0), (x1, y1), (x0, y1))
                if all(n in points for n in nodes):
                    share = between(self.low, self.high, sum(points[n] for n in nodes)/4)
                    pts = [self.at(*n, points[n]) for n in nodes]
                    out.append(poly(pts, f'fill="{t["surface"]}" fill-opacity=".55"'))
                    out.append(poly(pts, f'fill="{t["ok"]}" fill-opacity="{(.06 if faint else .1)+share*(.2 if faint else .55):.2f}" '
                                         f'stroke="{t["ok"]}" stroke-opacity=".45" stroke-width=".7"'))
        for node in self.order:
            if node in doubtful:
                x, y = self.at(*node, points.get(node))
                out.append(f'<path d="M{x-6:.1f} {y-6:.1f}l12 12m0 -12l-12 12" stroke="{t["bad"]}" stroke-width="2.6" stroke-linecap="round"/>')
            elif node in again:
                x, y = self.at(*node, points.get(node))
                out.append(f'<path d="M{x:.1f} {y-6:.1f}l6 6l-6 6l-6 -6z" fill="none" stroke="{t["action"]}" stroke-width="1.8"/>')
            elif node in points:
                if not faint:
                    x, y = self.at(*node, points[node])
                    out.append(f'<circle cx="{x:.1f}" cy="{y:.1f}" r="1.9" fill="{t["ok"]}"/>')
            else:
                x, y = self.at(*node)
                out.append(f'<ellipse cx="{x:.1f}" cy="{y:.1f}" rx="3.6" ry="2.7" fill="none" stroke="{t["titanium"]}" stroke-width="1.1"/>')
        if not faint:
            out += self.extremes(t, points)
        x, y = LEFT, HEIGHT-17
        if not faint:
            marks = (f'<ellipse cx="7" cy="0" rx="4.4" ry="3.4" fill="none" stroke="{t["titanium"]}" stroke-width="1.3"/>',
                     f'<rect y="-5" width="14" height="10" fill="{t["ok"]}" fill-opacity=".55" stroke="{t["ok"]}"/>',
                     f'<path d="M7 -6l6 6l-6 6l-6 -6z" fill="none" stroke="{t["action"]}" stroke-width="1.8"/>',
                     f'<path d="M2 -5l10 10m0 -10l-10 10" stroke="{t["bad"]}" stroke-width="2.4"/>')
            for mark, word in zip(marks, words):
                out += [f'<g transform="translate({x} {y-4})">{mark}</g>', self._text(t, x+21, y, word)]
                x += 44+len(word)*8
        if self.zoom:
            out.append(self._text(t, WIDTH-20, 24, f'{words[4]} ×{self.zoom/self.k:.0f}', 'end'))
        return ''.join(out)+'</svg>'

    def extremes(self, t, points):
        """Highest and lowest measures, with their value on a small plate."""
        out = []
        for best, value in ((max, self.high), (min, self.low)) if len(points) > 3 else ():
            x, y = self.at(*best(points, key=points.get), value)
            out += [f'<path d="M{x:.1f} {y-3:.1f}v-15" stroke="{t["strong"]}"/>',
                    f'<rect x="{x-34:.1f}" y="{y-37:.1f}" width="68" height="19" rx="5" fill="{t["surface"]}" fill-opacity=".88"/>',
                    self._text(t, x, y-23, f'{value:+.2f} mm', 'middle', 'strong')]
        return out

    def probe(self, t, points, position, following=(), pulse=None, contact=False, scale=1):
        """Needle at its real place. pulse: 0 to 1 since the last contact, None without."""
        x, y, z = position
        level = self.surface(points, x, y)
        near = points.get(min(points, key=lambda n: (n[0]-x)**2+(n[1]-y)**2)) if points else None
        base = level if level is not None else near
        inside = self.xs[0]-9 <= x <= self.xs[-1]+9 and self.ys[0]-9 <= y <= self.ys[-1]+9
        out = [self._open(scale, f'<linearGradient id="s"><stop stop-color="{t["strong"]}" stop-opacity=".7"/>'
                          f'<stop offset=".35" stop-color="{t["plate"]}" stop-opacity=".3"/><stop offset="1" stop-color="{t["plate"]}" stop-opacity=".6"/></linearGradient>')]
        ahead = [self.at(*n) for n in following]
        if len(ahead) > 1:
            out.append('<polyline points="'+' '.join(f'{a:.1f},{b:.1f}' for a, b in ahead)+f'" fill="none" stroke="{t["action"]}" '
                       'stroke-width="1.4" stroke-dasharray="3 4" stroke-linecap="round"/>')
        if inside:
            fx, fy = self.at(x, y, base)
            # The gap is drawn apart from the relief scale: 1 mm is 30 pixels, then slower up to Z10.
            gap = max(0.0, z-(base or 0.0))
            ty = max(74, fy-(30*gap if gap < 1 else 30+4*(min(gap, 10)-1)))
            edge = f'stroke="{t["titanium"]}" stroke-width="1.2" stroke-linejoin="round"'
            if fy-ty > 2:
                out.append(f'<path d="M{fx:.1f} {fy:.1f}V{ty:.1f}" stroke="{t["action"]}" stroke-dasharray="2 3"/>')
            out.append(f'<ellipse cx="{fx:.1f}" cy="{fy+1:.1f}" rx="7" ry="3" fill="{t["shade"]}" opacity=".35"/>')
            if pulse is not None and pulse < 1:
                r = 5+20*(1-(1-pulse)**2)
                out.append(f'<ellipse cx="{fx:.1f}" cy="{fy:.1f}" rx="{r:.1f}" ry="{r*.62:.1f}" fill="none" stroke="{t["ok"]}" '
                           f'stroke-width="2.4" stroke-opacity="{.9*(1-pulse):.2f}"/>')
            out += [f'<path d="M{fx:.1f} {ty:.1f}l-3 -13v-17h6v17z" fill="url(#s)" {edge}/>',
                    f'<path d="M{fx-9:.1f} {ty-66:.1f}v36h18v-36a9 3 0 0 0 -18 0z" fill="url(#s)" {edge}/>',
                    f'<path d="M{fx+3:.1f} {ty-22:.1f}q22 -4 26 -34" fill="none" stroke="{t["action"]}" stroke-width="1.8" stroke-linecap="round"/>',
                    f'<circle cx="{fx:.1f}" cy="{ty:.1f}" r="{4.6 if contact else 3}" fill="{t["ok" if contact else "action"]}"/>']
        return ''.join(out)+'</svg>'

    def depths(self, points, program):
        """[(depth, start, end)] of the cuts: measured surface minus asked height."""
        found = []
        for line in program.lines:
            if line.motion and line.path and None not in line.path[0] and max(line.path[0][2], line.path[-1][2]) < SURFACE:
                for a, b in zip(line.path, line.path[1:]):
                    level = self.surface(points, *b[:2])
                    if level is not None and a[:2] != b[:2] and b[2] < level:
                        found.append((level-b[2], a, b))
        return found

    def depth(self, t, points, cuts, title, scale=1):
        """Wider and stronger is deeper. Layer to lay over ground(faint=True)."""
        low, high = min(c[0] for c in cuts), max(c[0] for c in cuts)
        bands = [[] for _ in range(BANDS)]
        last = [None]*BANDS
        for value, a, b in cuts:
            n = min(BANDS-1, int(between(low, high, value)*BANDS))
            if last[n] != a:
                bands[n].append('M%.1f %.1f' % self.at(*a[:2], self.surface(points, *a[:2])))
            bands[n].append('L%.1f %.1f' % self.at(*b[:2], self.surface(points, *b[:2])))
            last[n] = b
        out = [self._open(scale)]
        style = [(1.0+.75*n, .45+.55*n/(BANDS-1)) for n in range(BANDS)]
        for band, (wide, solid) in zip(bands, style):
            out.append(f'<path d="{"".join(band)}" fill="none" stroke="{t["action"]}" stroke-width="{wide}" stroke-opacity="{solid:.2f}" '
                       'stroke-linecap="round" stroke-linejoin="round"/>')
        x, y = LEFT, HEIGHT-17
        out.append(self._text(t, x, y, title, colour='text'))
        x += 20+len(title)*7.4
        for n, (wide, solid) in enumerate(style):
            word = f'{low+(high-low)*n/BANDS:.2f}–{low+(high-low)*(n+1)/BANDS:.2f}'
            out += [f'<path d="M{x:.0f} {y-4}h22" stroke="{t["action"]}" stroke-width="{wide}" stroke-opacity="{solid:.2f}"/>',
                    self._text(t, x+28, y, word+(' mm' if n == BANDS-1 else ''))]
            x += 108
        return ''.join(out+self.extremes(t, points))+'</svg>'
