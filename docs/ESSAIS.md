
# UndA 1.5.1 — 17 décembre 2026

Correction de la revue des relevés en suivi continu (`unda/bridge.py`).
La condition des résultats `accepted`/`confirmed` était inversée : un relevé
propre levait `KeyError('accepted')` avant la génération du dossier adaptatif,
et un relevé suspect atteignait quand même le calcul. Le message de refus
utilisait aussi `tr` sans import local. Les branches sont rétablies et
couvertes par `tests/test_scan_outcome.py`. 67 tests OK. Aucun changement de
formule, de kit ni de seuil de qualité.

# UndA 1.5.0 — 17 décembre 2026

Reconnaissance des kits compacts **0,12–0,24 mm** (empreintes V2/V3), en plus
des lots R4, 0,10–0,18 et 0,12–0,18 conservés. Le moteur local embarque la
compensation d'enfoncement bornée sous la médiane des résidus lissés et le
plafond explicite 0,24 mm. Les profils sans les nouveaux champs gardent leur
comportement antérieur. Les tests hors machine couvrent les huit faces des deux
kits 0,12–0,24 et les plafonds 0,240 / 0,24010. Aucun essai matériel.

# UndA 1.1.2 — mode clair

Le fond du panneau Connexion restait sombre sous Yaru-dark avec le mode clair
d’UndA. Les réglages de couleur couvrent maintenant le conteneur de chaque
onglet, les menus, les sélections, les champs et le focus clavier.
[Aperçu de la fenêtre](light.png) · [Connexion](connection.png).

Sur écran virtuel, tests/ui_settings.py compare la couleur du texte déclarée
par GTK au fond dominant capturé dans la zone du libellé. Le calcul utilise
la luminance relative sRGB. Sur Yaru-dark, les 14 contrôles du parcours V3
donnent de 7,55:1 à 12,98:1. Le libellé du port atteint 12,14:1. Les mêmes
contrôles passent sur Adwaita et Yaru avec V2. La capture principale sombre
sous Yaru-dark est identique à celle d’avant la correction.

Le [seuil de contraste renforcé du W3C](https://www.w3.org/WAI/WCAG22/Understanding/contrast-enhanced.html)
sert de référence pour le texte. Ces vérifications ne couvrent pas tous les
états possibles et ne mesurent ni la luminosité physique de l’écran ni le confort individuel.

    GDK_BACKEND=x11 GTK_THEME=Yaru-dark xvfb-run -a /usr/bin/python3 -B tests/ui_settings.py cheminV3.zip

# UndA 1.1.0 — 15 décembre 2026

- 31 tests locaux hors matériel, dont les refus de privilèges simulés,
  les ports absents, occupés ou multiples, les réglages invalides et la persistance.
- Essai GTK sur écran virtuel en clair, sombre et système, français et anglais,
  changement de langue en conservant la sélection de la face B.
- Deux relectures des huit faces sur journaux synthétiques, en capture autonome
  et avec l’extension locale. Huit contrôles cuivre et quatre contours avec extension.
- Diagnostic sur le poste réel, adaptateur ttyUSB0 détecté, accès refusé au compte.
  Le changement de droits a été testé avec un substitut. L’authentification réelle
  reste à confirmer depuis le bureau. La détection ne garantit pas la connexion.
- Pas de lancement de la CNC, de nouveau test UGS connecté ni de qualification
  physique. Les tests précédents ci-dessous concernent exclusivement la version 1.0.

# UndA 1.0.0 — essais du 15 décembre 2026

## Résultat et périmètre

Environnement local Linux, Python système 3.14.8, GTK 3.24, UGS Linux x64
2.1.27, écran virtuel Xvfb. Aucun matériel connecté par l’application, aucune
commande série. Les préférences réelles du poste n’ont pas servi aux écritures.
Chaque démarrage de test utilise un dossier personnel Java isolé.

| Kit | Carte | Faces ouvertes dans UGS | Grille relue | Cuivre synthétique | Contour synthétique |
|---|---|---|---|---|---|
| V2 R4 | Bus Reader | A et B | 11 × 10 | 2 réussis | B réussi |
| V2 R4 | Gateway | A et B | 12 × 11 | 2 réussis | B réussi |
| V3 R4 | Bus Reader | A et B | 11 × 10 | 2 réussis | B réussi |
| V3 R4 | Gateway | A et B | 12 × 11 | 2 réussis | B réussi |

Le journal GUIBackend de l’application réelle confirme les huit chemins. Les
profils ont été relus après fermeture, sans différence des valeurs communes
comparées (axes auxiliaires et ancien champ de zéro exclus). Ce contrôle ne
mesure pas la position d’une sonde. L’adaptateur exige le lanceur, le module
de palpage et le cœur UGS de l’installation vérifiée. Sur 2.1.27, épaisseur
de plaque touchPlateThickness et ancien zéro autoLevelProbeZeroHeight doivent
être nuls. Une autre épaisseur ou une version inconnue bloque l’activation.

Le rejeu de huit journaux fictifs plats à hauteur nulle, en processus séparé
d’UGS, passe par le lecteur, la validation géométrique et le moteur local FIKA.
Durée observée sur ce poste pour les huit cas 72,06 secondes, pic résident du
processus Python 55 532 Kio. Ce chiffre exclut UGS et le bureau graphique.
Le contour B est vérifié séparément. Les essais de sélection graphique sur
écran virtuel couvrent les deux ZIP, les quatre cartes et les huit faces.

Les 21 tests unitaires et d’intégration isolent le stockage. Ils couvrent import
signé et non signé, session avec faux UGS, conservation du retour, chemins
interdits, liens, collision de noms, capacité disque, annulation, mesures non
finies ou dupliquées, refus d’une autre face, lancement impossible, verrou,
deux surveillances et épaisseur de plaque. Les commandes sont dans README.md.

## Limites et repli

La machine, le palpage physique, la qualité des relevés produits par un
contrôleur réel et la coexistence avec UGS sur le poste Lubuntu de 2 Go restent
à qualifier. Le logiciel ne vérifie pas le retournement de la carte ni l’état
réel d’Apply après intervention dans UGS. Il ne surveille que le premier
relevé d’une tentative. Un arrêt brutal peut laisser un état partiel, à
examiner sans reprendre de mouvement. Le calcul est local. Aucune synchronisation
réseau, aucun service distant, aucune décision d’intelligence artificielle.
Les modules du moteur sont figés à la construction et contrôlés à l’ouverture.
Un autre export impose une nouvelle validation de son adaptateur ou le mode
de capture générique. Aucune qualification de fabrication ne découle de ces essais.

## Reproduction intégrale avant empaquetage

Le scénario tests/ugs.sh a vérifié en plus les huit titres de fenêtre, la
fermeture d’UGS entre chaque face et l’absence de différence sur les paramètres
comparés. Durée du scénario 126,53 secondes. Pic résident maximal rapporté par
GNU time, 1 116 492 Kio pour un processus de la campagne, à distinguer de la
mémoire totale du poste. Sur Lubuntu 2 Go, vérifier la marge réelle avant
utilisation avec d’autres applications. Le raccourci desktop a été validé et
le lanceur installé a chargé le kit V2 avec un répertoire personnel temporaire.
