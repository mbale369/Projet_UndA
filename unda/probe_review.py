"""Identify suspect measurements and confirm them with fresh scans."""
from statistics import median

TOLERANCE_MM = 0.04


def suspects(values):
    xs = sorted({x for x, _ in values})
    ys = sorted({y for _, y in values})
    found = {}
    for left, x, right in zip(xs,xs[1:],xs[2:]):
        for below, y, above in zip(ys,ys[1:],ys[2:]):
            neighbours = [values[left,y],values[right,y],values[x,below],values[x,above]]
            delta = values[x,y] - median(neighbours)
            if abs(delta) > TOLERANCE_MM + 1e-9:
                found[x,y] = delta
    return found


class Review:
    """Confirmation par deux relevés propres concordants.

    Un relevé suspect ne détruit plus un relevé propre déjà candidat : deux
    relevés propres concordants peuvent être séparés par au plus un relevé
    suspect, dans une fenêtre de trois palpages. Les seuils ne changent pas.
    """

    MAX_INTERVENING_SUSPECTS = 1

    def __init__(self):
        self.reset()

    def reset(self):
        self.needs_confirmation = False
        self.candidate = None
        self.intervening_suspects = 0

    def evaluate(self, values, legacy_quality):
        flagged = suspects(values)
        if legacy_quality['status'] == 'FAIL':
            for node in legacy_quality['worst_nodes']:
                if abs(node['residual_mm']) > TOLERANCE_MM:
                    flagged.setdefault((node['x'],node['y']),node['residual_mm'])
        if flagged or legacy_quality['status'] == 'FAIL':
            self.needs_confirmation = True
            if self.candidate is not None:
                self.intervening_suspects += 1
                if self.intervening_suspects > self.MAX_INTERVENING_SUSPECTS:
                    self.candidate = None
                    self.intervening_suspects = 0
            return 'suspect', flagged
        if not self.needs_confirmation:
            return 'accepted', {}
        if self.candidate is None:
            self.candidate = values.copy()
            self.intervening_suspects = 0
            return 'repeat', {}
        if self.candidate.keys() != values.keys():
            self.candidate = values.copy()
            self.intervening_suspects = 0
            return 'repeat', {}
        differences = {p: z-self.candidate[p] for p,z in values.items()
                       if abs(z-self.candidate[p]) > TOLERANCE_MM + 1e-9}
        if differences:
            self.candidate = values.copy()
            self.intervening_suspects = 0
            return 'unstable', differences
        self.reset()
        return 'confirmed', {}
