"""Lots FIKA reconnus : une seule fiche par lot, à compléter ici seulement.

Ajouter un lot : une entrée LOTS avec les deux empreintes SHA-256 des ZIP
vérifiés. L'import, le libellé, la broche et les bornes en découlent.
Une borne absente de la fiche n'est pas contrôlée.
"""
from dataclasses import dataclass, field


@dataclass(frozen=True)
class Lot:
    name: str
    label: str
    nominal: float        # profondeur de base, mm
    extra: float          # ajout maximal, mm
    v2: str               # SHA-256 du ZIP V2
    v3: str               # SHA-256 du ZIP V3
    spindle: int = 0      # consigne S ; 0 = non annoncée dans les anciens kits
    context: dict = field(default_factory=dict)   # bornes de WORKFLOW_CONTEXT.json
    adaptive: dict = field(default_factory=dict)  # bornes du profil de chaque face


SAG = dict(sag_boost_max_mm=.10, sag_start_mm=.02, sag_end_mm=.10, edge_boost_max_mm=.02)


def targeted(revision, boost=.012, **more):
    """Bornes de la formule low_reference_targeted_v2."""
    return dict(context=dict(SAG, formula_revision=revision, **more),
                adaptive=dict(SAG, algorithm='low_reference_targeted_v2', edge_fade_mm=10.,
                              gain=.25, threshold_mm=.06, boost_start_mm=.10,
                              boost_end_mm=.14, boost_max_mm=boost,
                              **{k: v for k, v in more.items() if k == 'historic_cap_mm'}))


BOSS = targeted('V2_EDGE_SAG_BOSS_015_CAP041', boost=.08, historic_cap_mm=.14, boost_max_mm=.08)

# Kits d'origine, sans profil compact.
ORIGINAL = {
    '97b08ab20378890d201d40942da02dd3bf6a47898947dc16d96f723e14890252': 'V2',
    '541e38ed3880d6189f8dc6aee72f42c4bd97833f76c9a56f870bef6797a78a6a': 'V3',
}

LOTS = (
    Lot('COMPACT', '0,10–0,18', 0.10, 0.08,
        'bd64afc66b5658622ee2e9ae9d256f8fad1d5601f63623cb12ef194a218fe6f3',
        '06a3ae9cd4c62de3e1312174da994d0e68731f4b52efb7b3b5a68f336469c090'),
    Lot('COMPACT_012', '0,12–0,18', 0.12, 0.06,
        '43bc2956b066c037cdca220c3e0e146bd4121031326eb119ef1685d4651a57be',
        'a9350ddffaa2f77379c38a8538b5434344365af38e80297451239d6fff58a0ea'),
    Lot('COMPACT_024', '0,12–0,24', 0.12, 0.12,
        '33cea7dbf7324e936d9048a0465480c60275a7a0cd4b014f2e874313cfc226fc',
        '03b991e44c64f0cc1c2cb1106906f4864f22abf33d642036c532597a0fd6428f'),
    Lot('COMPACT_S200', '0,12–0,24 · S200', 0.12, 0.12,
        'c1fd48d37c6f124f77f9b31385ab8907a7a2d20798bc1ac71fbd4650886c9de0',
        '0158812d41b5a689d8318b32a63e5722d9b7ceeda5dc3c03651b760486d0c045',
        spindle=200),
    Lot('COMPACT_018_CAP033_S200', '0,18–0,33 · S200', 0.18, 0.15,
        'bdd12c7a126588b43a140716dd8594275ce61dc6cedd73654f242e63b72bb8b8',
        '77c6d886d146a5a797b1386b060a350a3fc5e989aabd044b0e53fa959deb0734',
        spindle=200, **targeted('V2_EDGE_SAG_018_CAP033')),
    Lot('COMPACT_015_CAP033_S200', '0,15–0,33 · S200', 0.15, 0.18,
        '07d1142d61823a2743d695ddea527b5a524d107021bfc2dcb2a61be4b1a48c50',
        '238a5a13a20ebd139451067514179d0ea43bbed3e1f28aa26f805334ec0d3356',
        spindle=200, **targeted('V2_EDGE_SAG_015_CAP033')),
    Lot('COMPACT_015_CAP033_S180', '0,15–0,33 · S180', 0.15, 0.18,
        '22341aee4b2122babd67dfe27f2ac9f980158a5f4ef4a7fade0695aaf4e4f62a',
        '121d1c083d1b740095194df47eeb651d205327b6f836b3936fbe5d18c1ff29d7',
        spindle=180, **targeted('V2_EDGE_SAG_015_CAP033')),
    Lot('COMPACT_015_CAP041_BOSS_S180', '0,15–0,41 bosses · S180', 0.15, 0.26,
        '747fcbe61a00b8edea812428fafb2319982b2f81a931f44ca9adef8c382dc2b5',
        '810e0dd7b033c685c79fa2f259a8bd45cbf0f462cc99ca76078f13d4e2fedea1',
        spindle=180, **BOSS),
    # Lot 12 : mêmes profondeurs que le lot bosses, deux tours de fraise au lieu de trois.
    Lot('COMPACT_015_CAP041_BOSS_S180_2PASSES', '0,15–0,41 bosses · S180 · 2 passes', 0.15, 0.26,
        '6725770d63225b95cc7d122b592f4a2311532a6852c82ee51809b922a084f85f',
        'bfc6e55484b0bc50a46163932cd7bf2183f55416f5030fb6fec0a00645ba6155',
        spindle=180, context=dict(BOSS['context'], lateral_passes=2, isolation_width_mm=.2625),
        adaptive=BOSS['adaptive']),
    # Lot 13 : parcours du lot 12, l'ajout suit la hauteur du bombé jusqu'au même plafond.
    Lot('COMPACT_015_CAP041_BOMBE_S180_2PASSES', '0,15–0,41 plaque bombée · S180 · 2 passes', 0.15, 0.26,
        '7210a00f40f053a49b198eb7a1214614938fa35920a9213d8ae2e869888d9082',
        'ed9910415853f038071d23ab7e5493d30acba45cb150a1c46ec9239b12d3f0c4',
        spindle=180, context=dict(BOSS['context'], formula_revision='V2_BOW_015_CAP041',
                                  lateral_passes=2, isolation_width_mm=.2625),
        adaptive=dict(BOSS['adaptive'], bow_floor_mm=.10, bow_full_mm=.20)),
    # Même lot 13, étape 09 à 2,0 mm pour les plaques de 2 mm.
    Lot('COMPACT_015_CAP041_BOMBE_S180_2PASSES_DECOUPE_2MM',
        '0,15–0,41 plaque bombée · S180 · 2 passes · découpe 2 mm', 0.15, 0.26,
        '711eeac8b406a0846925ab09dad523f38301e9309b0e57376edc7f423f742127',
        'ac9a31a84f66b09ce2c1371815cd497c99a87c6c2cfb4e39a882fd192c06a8a0',
        spindle=180, context=dict(BOSS['context'], formula_revision='V2_BOW_015_CAP041',
                                  lateral_passes=2, isolation_width_mm=.2625,
                                  outline_depth_mm=2., outline_release_depth_mm=2.),
        adaptive=dict(BOSS['adaptive'], bow_floor_mm=.10, bow_full_mm=.20)),
)


def pins(name):
    lot = next(lot for lot in LOTS if lot.name == name)
    return {lot.v2: 'V2', lot.v3: 'V3'}


BY_PIN = {pin: lot for lot in LOTS for pin in (lot.v2, lot.v3)}
