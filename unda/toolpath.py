"""2.5D view of a program and of the tool. Display only, no machine and no decision.

Legend, same in both themes: titanium = to do, jade = done, amber = tool and next moves.
"""
from html import escape
import math

WIDTH, HEIGHT = 860, 440
LEFT, BOTTOM, WIDE, HIGH = 34, 372, 690, 285
LEAN, FLAT = .2, .74
SURFACE = 1.0       # A feed below this height is a cut: the adaptive files follow the copper.
DRILL = -1.0
GAUGE = 772


class Scene:
    def __init__(self, program, others=()):
        """others: programs already done on the same face, to be shown in the same frame."""
        self.program = program
        every = (program, *others)
        lo = [min(p.low[k] for p in every) for k in range(3)]
        hi = [max(p.high[k] for p in every) for k in range(3)]
        self.x0, self.y0 = lo[0]-3, lo[1]-3
        self.w, self.h = max(hi[0]-lo[0], 10)+6, max(hi[1]-lo[1], 10)+6
        # Room for the spindle at Z10 above the back edge.
        self.k = min(WIDE/(self.w+LEAN*self.h), HIGH/(FLAT*self.h), (BOTTOM-94)/(FLAT*self.h+10))
        self.left = LEFT+(WIDE-self.k*(self.w+LEAN*self.h))/2
        self.top = max(10.0, hi[2])
        self.deep = min(-.5, lo[2])

    def at(self, x, y, z=0.0):
        u, v = x-self.x0, y-self.y0
        return self.left+self.k*(u+LEAN*v), BOTTOM-self.k*(FLAT*v+max(z, 0))

    def _trace(self, lines, kind):
        """One path string for a group of lines: 'cut', 'rapid' or 'hole'."""
        out, last = [], None
        for line in lines:
            path = line.path
            if not path or None in path[0]:
                continue
            a, b = path[0], path[-1]
            flat = math.dist(a[:2], b[:2]) < .001 and len(path) == 2
            cut = line.motion != 0 and max(a[2], b[2]) < SURFACE
            if kind == 'hole':
                if flat and b[2] <= DRILL and b[2] < a[2]:
                    x, y = self.at(*b[:2])
                    out.append(f'M{x-3:.1f} {y:.1f}a3 2.3 0 1 0 6 0a3 2.3 0 1 0 -6 0')
                continue
            if flat or cut != (kind == 'cut'):
                continue
            if a != last:
                x, y = self.at(*a[:2])
                out.append(f'M{x:.1f} {y:.1f}')
            for p in path[1:]:
                x, y = self.at(*p[:2])
                out.append(f'L{x:.1f} {y:.1f}')
            last = b
        return ''.join(out)

    @staticmethod
    def _open(scale, defs=''):
        return (f'<svg xmlns="http://www.w3.org/2000/svg" width="{WIDTH*scale:.0f}" height="{HEIGHT*scale:.0f}" '
                f'viewBox="0 0 {WIDTH} {HEIGHT}"><defs>{defs}</defs>')

    def base(self, t, words, scale=1, colour='ok'):
        """Plate, whole path and gauge. words: to do, done, tool, copper."""
        x0, y0, x1, y1 = self.x0, self.y0, self.x0+self.w, self.y0+self.h
        a, b, c, d = (self.at(*p) for p in ((x0, y0), (x1, y0), (x1, y1), (x0, y1)))
        poly = lambda pts, extra: '<polygon points="'+' '.join(f'{x:.1f},{y:.1f}' for x, y in pts)+f'" {extra}/>'
        down = lambda p: (p[0], p[1]+11)
        edge = f'stroke="{t["titanium"]}" stroke-linejoin="round"'
        text = lambda x, y, s, anchor='start': (f'<text x="{x:.0f}" y="{y:.0f}" font-family="sans-serif" font-size="13" '
                                                f'text-anchor="{anchor}" fill="{t["muted"]}">{escape(s)}</text>')
        out = [self._open(scale, f'<linearGradient id="p" x2=".7" y2="1"><stop stop-color="{t["strong"]}" stop-opacity=".17"/>'
               f'<stop offset=".45" stop-color="{t["plate"]}" stop-opacity=".1"/><stop offset="1" stop-color="{t["plate"]}" stop-opacity=".24"/></linearGradient>'
               f'<linearGradient id="g"><stop stop-color="{t["strong"]}" stop-opacity=".3"/><stop offset=".35" stop-color="{t["plate"]}" stop-opacity=".08"/>'
               f'<stop offset="1" stop-color="{t["plate"]}" stop-opacity=".28"/></linearGradient>'),
               f'<ellipse cx="{(a[0]+b[0])/2:.0f}" cy="{a[1]+20:.0f}" rx="{(b[0]-a[0])*.52:.0f}" ry="7" fill="{t["shade"]}" opacity=".25"/>',
               poly([a, b, down(b), down(a)], f'fill="{t["plate"]}" fill-opacity=".34" {edge}'),
               poly([b, c, down(c), down(b)], f'fill="{t["plate"]}" fill-opacity=".2" {edge}'),
               poly([a, b, c, d], f'fill="url(#p)" {edge} stroke-width="1.4"'),
               f'<path d="M{d[0]+5:.1f} {d[1]+3:.1f}L{c[0]-6:.1f} {c[1]+3:.1f}" stroke="{t["strong"]}" stroke-opacity=".35"/>']
        lines = self.program.lines
        line = f'fill="none" stroke="{t["titanium"]}" stroke-linejoin="round" stroke-linecap="round"'
        out += [f'<path d="{self._trace(lines, "rapid")}" {line} stroke-width=".7" stroke-opacity=".3" stroke-dasharray="2 4"/>',
                f'<path d="{self._trace(lines, "cut")}" {line} stroke-width="1" stroke-opacity=".62"/>',
                f'<path d="{self._trace(lines, "hole")}" {line} stroke-width="1.1"/>']
        if x0 <= 0 <= x1 and y0 <= 0 <= y1:         # Where the operator makes X0 Y0.
            x, y = self.at(0, 0)
            out += [f'<path d="M{x-9:.1f} {y:.1f}h18M{x-7*LEAN:.1f} {y+7:.1f}L{x+7*LEAN:.1f} {y-7:.1f}" stroke="{t["action"]}" stroke-width="2"/>',
                    text(x-12, y+4, 'X0 Y0', 'end') if x > 70 else text(x+12, y+18, 'X0 Y0')]
        # Height gauge: the copper is the reference, below it is enlarged.
        zero = self.level(0)
        out += [f'<rect x="{GAUGE}" y="60" width="20" height="312" rx="10" fill="url(#g)" {edge}/>',
                f'<path d="M{GAUGE-8} {zero:.1f}h36" stroke="{t["strong"]}" stroke-width="2"/>',
                text(GAUGE+34, zero+4, words[3]), text(GAUGE+34, self.level(10)+4, 'Z10'), text(GAUGE+10, 46, 'Z mm', 'middle')]
        x = LEFT
        for key, word in zip(('titanium', colour, 'action'), words):
            mark = (f'<circle cx="{x+9}" cy="{HEIGHT-19}" r="4.5" fill="{t[key]}"/>' if key == 'action' else
                    f'<path d="M{x} {HEIGHT-19}h18" stroke="{t[key]}" stroke-width="{3 if key == colour else 1.4}" stroke-linecap="round"/>')
            out += [mark, text(x+26, HEIGHT-14, word)]
            x += 52+len(word)*8
        return ''.join(out)+'</svg>'

    def level(self, z):
        """Gauge height in pixels. 0 to 10 mm above, 0 to the deepest point below."""
        zero = 270
        return max(68, zero-min(z, self.top)/self.top*190) if z >= 0 else min(364, zero+z/self.deep*82)

    def done(self, t, lines, scale=1, colour='ok'):
        """Only the lines finished since the last call, to be laid over the scene."""
        line = f'stroke="{t[colour]}" stroke-linejoin="round" stroke-linecap="round"'
        return (self._open(scale)+f'<path d="{self._trace(lines, "cut")}" fill="none" {line} stroke-width="{3.2 if colour == "strong" else 1.9}"/>'
                f'<path d="{self._trace(lines, "hole")}" fill="{t["bg"]}" {line} stroke-width="2.2"/></svg>')

    def tool(self, t, position, spinning, turn=0.0, current=None, following=(), scale=1, colour='ok'):
        """Tool, contact shadow, line under way and next moves. turn: 0 to 1, spindle mark."""
        x, y, z = position
        fx, fy = self.at(x, y)
        tx, ty = self.at(x, y, z)
        out = [self._open(scale, f'<linearGradient id="s"><stop stop-color="{t["strong"]}" stop-opacity=".62"/>'
               f'<stop offset=".3" stop-color="{t["plate"]}" stop-opacity=".3"/><stop offset="1" stop-color="{t["plate"]}" stop-opacity=".55"/></linearGradient>')]
        ahead = self._trace(following, 'cut')+self._trace(following, 'rapid')
        if ahead:
            out.append(f'<path d="{ahead}" fill="none" stroke="{t["action"]}" stroke-width="1.8" stroke-dasharray="5 4" stroke-linecap="round"/>')
        if current and current.path and None not in current.path[0] and current.motion and z < SURFACE and max(current.path[0][2], current.path[-1][2]) < SURFACE:
            # On an arc, only the chords already passed.
            near = min(range(len(current.path)), key=lambda i: math.dist(current.path[i], position)) if len(current.path) > 2 else 0
            pts = [self.at(*p[:2]) for p in current.path[:near+1]]+[(fx, fy)]
            out.append('<polyline points="'+' '.join(f'{a:.1f},{b:.1f}' for a, b in pts)+f'" fill="none" stroke="{t[colour]}" stroke-width="1.9" stroke-linecap="round"/>')
        far = min(1.0, max(0.0, z)/10)
        out.append(f'<ellipse cx="{fx+6*far:.1f}" cy="{fy+2:.1f}" rx="{8+8*far:.1f}" ry="{3+2.4*far:.1f}" fill="{t["shade"]}" opacity="{.42-.24*far:.2f}"/>')
        if z > .5:
            out.append(f'<path d="M{fx:.1f} {fy:.1f}L{tx:.1f} {ty:.1f}" stroke="{t["action"]}" stroke-width="1" stroke-dasharray="2 3"/>')
        edge = f'stroke="{t["titanium"]}" stroke-width="1.2" stroke-linejoin="round"'
        out += [f'<path d="M{tx:.1f} {ty:.1f}l-4 -14v-14h8v14z" fill="url(#s)" {edge}/>',
                f'<path d="M{tx-8:.1f} {ty-40:.1f}l3 12h10l3 -12z" fill="url(#s)" {edge}/>',
                f'<path d="M{tx-15:.1f} {ty-86:.1f}v43a15 5 0 0 0 30 0v-43z" fill="url(#s)" {edge}/>',
                f'<ellipse cx="{tx:.1f}" cy="{ty-86:.1f}" rx="15" ry="5" fill="{t["raised"]}" {edge}/>',
                f'<path d="M{tx-10:.1f} {ty-80:.1f}v34" stroke="{t["strong"]}" stroke-width="1.6" stroke-opacity=".5" stroke-linecap="round"/>']
        if spinning:
            # The mark goes round the collet; drawn only while it faces the viewer.
            for part in (0, .5):
                angle = 2*math.pi*((turn+part) % 1)
                if math.sin(angle) > 0:
                    out.append(f'<path d="M{tx+7*math.cos(angle):.1f} {ty-38:.1f}l{-2.5*math.cos(angle):.1f} 9" stroke="{t["action"]}" stroke-width="2.4" stroke-linecap="round"/>')
        else:
            out.append(f'<rect x="{tx-5:.1f}" y="{ty-37:.1f}" width="10" height="7" rx="1.5" fill="{t["raised"]}" {edge}/>')
        out.append(f'<circle cx="{tx:.1f}" cy="{ty:.1f}" r="3.2" fill="{t["action"]}"/>')
        level = self.level(z)
        out += [f'<path d="M{GAUGE-14} {level-7:.1f}l12 7l-12 7z" fill="{t["action"]}"/>',
                f'<path d="M{GAUGE-2} {level:.1f}h24" stroke="{t["action"]}" stroke-width="2.4"/>']
        return ''.join(out)+'</svg>'
