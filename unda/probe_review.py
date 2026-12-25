"""Identify suspect measurements and confirm them with fresh scans."""
from statistics import median

# Seuil de revue (médiane des quatre voisins). Relevé le 23 décembre 2026 de
# 0,04 à 0,06 mm : un écart local de 0,0435 mm suffisait à bloquer un scan par
# ailleurs conforme (moteur FIKA WARN, sans blocage). Les vrais pics (>= 0,064
# sur les relevés réels disponibles) restent détectés et refusés.
TOLERANCE_MM = 0.06
# Tolérance de concordance entre deux relevés propres consécutifs : conservée
# à 0,04 mm pour ne pas relâcher la confirmation.
CONFIRMATION_TOLERANCE_MM = 0.04
# Bords : 11 relevés réels (418 points de bord) donnent 0,030 mm au 99e centile
# et 0,060 mm au maximum. 0,07 mm n'en refuse aucun et détecte plus de 99 %
# des faux contacts simulés de 0,15 mm.
EDGE_TOLERANCE_MM = 0.07


def edge_suspects(values, xs, ys):
    """Compare un bord à ses voisins du bord et à la pente qui vient de l'intérieur.

    Un point n'est suspect que si les deux directions le contredisent dans le
    même sens. Un voisin aberrant seul ne suffit donc pas à l'accuser.
    """
    if min(len(xs), len(ys)) < 3:
        return {}
    def gap(line, k, z):
        last = len(line)-1
        a, b = (1, 2) if k == 0 else (last-1, last-2) if k == last else (k-1, k+1)
        (ca, za), (cb, zb) = line[a], line[b]
        return z - (za + (zb-za)*(line[k][0]-ca)/(cb-ca))
    found = {}
    for i, x in enumerate(xs):
        for j, y in enumerate(ys):
            if 0 < i < len(xs)-1 and 0 < j < len(ys)-1:
                continue
            across = gap([(c, values[c, y]) for c in xs], i, values[x, y])
            along = gap([(c, values[x, c]) for c in ys], j, values[x, y])
            delta = min(across, along, key=abs)
            if across*along > 0 and abs(delta) > EDGE_TOLERANCE_MM + 1e-9:
                found[x, y] = delta
    return found


def suspects(values):
    xs = sorted({x for x, _ in values})
    ys = sorted({y for _, y in values})
    found = edge_suspects(values, xs, ys)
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
                       if abs(z-self.candidate[p]) > CONFIRMATION_TOLERANCE_MM + 1e-9}
        if differences:
            self.candidate = values.copy()
            self.intervening_suspects = 0
            return 'unstable', differences
        self.reset()
        return 'confirmed', {}
