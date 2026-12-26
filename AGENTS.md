# UndA

Assistant local hors ligne pour les kits d’usinage et Universal Gcode Sender (UGS).
Application Python GTK 3. Les décisions et essais prévus sont dans docs/PLAN.html.

## Arborescence — emplacements à respecter

- docs/PLAN.html contient le plan, les critères de validation et la maquette.
- AGENTS.md porte les invariants. Ajouter les chemins de code et tests à leur création.

Développer indépendamment des projets de circuits. Aucune dépendance opérationnelle
au dépôt FIKA. Respecter son contrat docs/guides/CONTRAT_PORTABILITE_CNC.md pour
l’adaptateur historique. Aucun script de ZIP importé ne doit être exécuté.
Ne pas écrire dans la configuration réelle pour les tests. Utiliser un profil
isolé, un faux UGS puis un UGS hors machine. Ne jamais commander le port série,
le palpage ou la coupe. Préserver mesures, journaux, réglages et archives d’origine.
Un seul propriétaire de la configuration et du journal. Refuser les versions
inconnues en mode actif. Aucun envoi externe ni dépendance installée implicitement.

- unda/ : import, contrôles, sessions, interface et intégration UGS.
- tests/ : scénarios isolés, sans matériel. docs/ : guide et plan.
- tools/diagnostics/ : scripts historiques PINOS et notices de référence ; ne pas exécuter sur un profil réel sans validation.
- prepare.py : assemble le module facultatif engine/ hors Git depuis les sources FIKA de confiance.
- dist/ : paquets locaux hors Git. install.sh : installation par utilisateur.
- Lancer ./UndA, ./UndA --classique ou ./UndA --doctor. Tests avec /usr/bin/python3 -B -m unittest discover -s tests.
- tests/isolation.py : dossier personnel temporaire, à importer avant unda dans chaque test_*.py.
- tests/run.sh : tous les contrôles hors machine ; deux kits R4 en option pour les rejeux et l'interface.
- unda/style.py : palettes X-Ray Black sombre et claire ; ne pas mettre de couleur ailleurs. unda/probe_map.py : carte des points, affichage seul, aucune décision de qualité.
- unda/kits.py : une fiche par lot FIKA (empreintes, broche, bornes). Seul fichier à compléter pour un nouveau lot.
- unda/diagnostic.py : ZIP de diagnostic en lecture seule. Ne jamais y appeler tools/diagnostics/corriger-epaisseur-sonde.sh, qui modifie le profil UGS.
- unda/checkpoints.py : pauses programmées à Z10. unda/probe_review.py : seuils intérieur 0,06 mm et bords 0,07 mm, réglés sur les relevés réels ; les rejouer avant tout changement.
- unda/control.py : aucune écriture disque dans la boucle de dialogue avec UGS (fil séparé). Play attend l'enregistrement durable.

## UndA 1.1

Le mode autonome et les tests unitaires doivent fonctionner sans engine/.
Les paquets publics excluent ce moteur. Les préférences sont dans unda/preferences.py,
les traductions dans unda/i18n.py et le diagnostic dans unda/ports.py.
Aucune ouverture de port. Correction limitée au périphérique identifié après
confirmation et authentification Linux, sans élargir les droits du groupe.
Ne pas relancer le test UGS réel si un adaptateur est branché.
- archives/ conserve les anciens paquets et leurs inventaires hors Git. docs/INSTALLATION.md accompagne le ZIP Lubuntu.

## Pilotage facultatif 1.3

Seule exception à la règle de lecture seule pour l’application, sur demande explicite de Kiunda et confirmation à chaque lancement (interrupteur activé au départ depuis le 25 décembre 2026, réglable), la pause et la reprise du même envoi via UGS. Aucun accès direct au port, aucune coupe lancée par UndA. Ne jamais activer le pilotage sur matériel réel pendant les tests. Sources dans unda/control.py et unda/UndaLink.java, extension locale unda/unda-link.jar reconstruite avec tests/build_link.sh. Les tests de décodage tests/LinkTest.java utilisent des états synthétiques.

## UndA 1.6.2 — lot FIKA 0,18–0,33 S200, 23 décembre 2026

Reconnaît les deux nouvelles empreintes V2/V3 du lot compact `018_CAP033_S200`
(profil explicite nominal 0,18 mm, ajout 0,15 mm, plafond total 0,33 mm,
broche S200) dans `COMPACT_018_CAP033_S200_PINS`, avec libellé `0,18–0,33 · S200`
et vérification des bornes (sag 0,10 / rampe 0,02..0,10, renfort bord 0,02, gain
0,25, seuil 0,06, rampe boost 0,10..0,14, boost 0,012). Les anciennes empreintes
sont conservées. Le moteur de confiance est reconstruit par `prepare.py` depuis
les sources FIKA validées (empreintes dans `unda/engine.json`). Tests ajoutés :
`tests/test_compact_018.py`. Installateur : versions historiques 1.5.1, 1.5.2,
1.6.0 et 1.6.1 acceptées en `--upgrade` vers 1.6.2. Pas de nouveau stationnement
GRBL ni de reprise après perte de position. Aucun essai matériel dans cette livraison.

## UndA 1.6.3 — lot FIKA 0,15–0,33 S200, 23 décembre 2026

Reconnaît les deux nouvelles empreintes V2/V3 du lot compact `015_CAP033_S200`
(profil explicite nominal 0,15 mm, ajout 0,18 mm, plafond total 0,33 mm, broche
S200) dans `COMPACT_015_CAP033_S200_PINS`, avec libellé `0,15–0,33 · S200` et
vérification des bornes (formula_revision `V2_EDGE_SAG_015_CAP033`, sag 0,10 /
rampe 0,02..0,10, renfort bord 0,02, gain 0,25, seuil 0,06, rampe boost
0,10..0,14, boost 0,012). Le lot 0,18–0,33 et les lots précédents restent
reconnus. Moteur de confiance reconstruit par `prepare.py` depuis FIKA.
Tests : `tests/test_compact_015.py`. Installateur : 1.5.1 à 1.6.2 acceptés en
`--upgrade` vers 1.6.3. Pas de nouveau stationnement GRBL ni de reprise après
perte de position. Aucun essai matériel dans cette livraison.

## UndA 1.6.4 — lot FIKA 0,15–0,33 S180, 23 décembre 2026

Reconnaît les deux nouvelles empreintes V2/V3 du lot compact `015_CAP033_S180`
(profil explicite nominal 0,15 mm, ajout 0,18 mm, plafond total 0,33 mm,
broche S180) dans `COMPACT_015_CAP033_S180_PINS`, avec libellé `0,15–0,33 · S180`
et contrôle `spindle_command==180`. Le lot 0,15–0,33 S200 et les précédents
restent reconnus. Moteur de confiance reconstruit par `prepare.py` depuis FIKA.
Tests : `tests/test_compact_015_s180.py`. Installateur : 1.5.1 à 1.6.3 acceptés
en `--upgrade` vers 1.6.4. Pas de nouveau stationnement GRBL ni de reprise après
perte de position. Aucun essai de coupe dans cette livraison.

## UndA 1.6.5 — lot FIKA 0,15–0,41 bosses renforcées S180, 23 décembre 2026

Reconnaît les deux nouvelles empreintes V2/V3 du lot compact
`015_CAP041_BOSS_S180` (nominal 0,15 mm, `historic_cap_mm` 0,14, boost 0,08,
ajout 0..0,26, plafond total 0,41 mm, broche S180) dans
`COMPACT_015_CAP041_BOSS_S180_PINS`, libellé `0,15–0,41 bosses · S180`, avec
contrôle du profil dédié (à ne pas confondre avec les lots 0,15/0,18 à boost
0,012). Le lot 0,15–0,33 S180 et les précédents restent reconnus. Moteur de
confiance reconstruit par `prepare.py` depuis FIKA. Tests :
`tests/test_compact_015_boss.py`. Installateur : 1.5.1 à 1.6.4 acceptés en
`--upgrade` vers 1.6.5. Aucun essai matériel dans cette livraison.

## UndA 1.6.6 — seuil de revue des points suspects à 0,06 mm, 23 décembre 2026

Le relevé réel `20261002-222106` du lot 11 était refusé par la revue UndA sur
un écart local de 0,0435 mm à X76 Y−78 (seuil 0,04 mm), alors que le moteur
FIKA l'avait classé WARN sans blocage. `probe_review.TOLERANCE_MM` passe de
0,04 à 0,06 mm ; la tolérance de confirmation entre deux relevés propres reste
`CONFIRMATION_TOLERANCE_MM = 0,04`. Tests : `tests/test_probe_review.py`
(Tolerance006Test). Simulation sur 11 relevés réels PINOS : 3 gagnés
(0,0435..0,046), 4 vrais pics restent refusés (0,064..0,1195). Le relevé
222106 produit désormais GRAVURE_ADAPTATIVE (audit PASS). Installateur : 1.5.1
à 1.6.5 acceptés vers 1.6.6. Aucun essai matériel.

## UndA 1.6.7 — bords, pauses Z10 et diagnostic, 25 décembre 2026

Bords de la grille contrôlés (0,07 mm), suivi résistant aux erreurs, fiche unique
des lots avec le lot 12, fin d'arrêt de broche par l'extension, copies avec pauses
à Z10 et diagnostic vers clé USB. Détails et limites dans `docs/ESSAIS.md`.
Paquet léger : `python3 package.py --with-engine`, sans UGS ; `package.py` écarte
photos et pages internes (`analyse-*`, `production-*`). Installateur : 1.0.0 à
1.6.6 acceptées en `--upgrade`. Aucun essai matériel dans cette livraison.

## UndA 1.6.8 — hauteur corrigée une seule fois, 25 décembre 2026

Kits FIKA : `bridge.preflight(corrected=True)` écrit `applyToGcode=False`. Ne pas
le remettre à True : le fichier corrigé contient déjà la hauteur. Alertes `TWICE`
et `RAW` dans `UndaLink.heightAlert` et `control.ALERTS`, lecture seule. Le Z
affiché par UGS n'est pas la profondeur : profondeur = hauteur du cuivre − Z.
Diagnostic de gravure : `tools/diagnostics/diagnostic-gravure.sh`.

## UndA 1.6.9 — lot 13 plaque bombée et diagnostic, 25 décembre 2026

Lot `015_CAP041_BOMBE_S180_2PASSES` : bornes `bow_floor_mm` 0,10 et `bow_full_mm`
0,20 dans `unda/kits.py`, formule dans FIKA (`experimental_relief_depth.py`), moteur
reconstruit par `prepare.py`. Diagnostic : toujours demander clé ou PC, ne rien
proposer pendant une coupe (`CUTTING` dans `unda/app.py`), lire les fichiers envoyés
par UGS sans les modifier (`diagnostic.UGS_TEMP`). Limites dans `docs/ESSAIS.md`.

## UndA 1.7.0 — audit de sécurité, 25 décembre 2026

Le moteur s'exécute depuis les octets vérifiés (`unda/trusted.py`) : ne jamais remettre
`engine/` dans `sys.path`. `install.sh` refuse tout fichier absent de `SHA256SUMS`.
Bornes de sonde des kits signés dans `unda/core.py`. Attaques rejouées par
`tests/test_security.py`. Le dépôt GitHub est public : ni photo d'atelier, ni page
interne, ni `engine/`. Détails et limites dans `docs/ESSAIS.md`.

## UndA 1.7.1 — découpe des plaques de 2 mm, 25 décembre 2026

Lot `015_CAP041_BOMBE_S180_2PASSES_DECOUPE_2MM` : étape 09 à 2,0 mm, bornes
`outline_depth_mm` et `outline_release_depth_mm` dans `unda/kits.py`. Sans ce champ,
le moteur exige 2,3 mm. Les deux versions du lot 13 restent reconnues.

## UndA 1.8.0 — autonome, étapes 1 et 2, 26 décembre 2026

Chantier en cinq étapes, détails et limites dans `docs/ESSAIS.md`. Étape 1 : simulation seule.
- unda/gcode.py : lecture et refus des parcours. unda/grbl.py : réponses de GRBL et réglages attendus de la CNC.
- unda/virtual_cnc.py : CNC virtuelle. unda/sender.py : moteur d'envoi, une ligne confirmée à la fois, sans code de port.
- unda/toolpath.py : vue 2.5D, affichage seul. unda/simulator.py : fenêtre « Simuler un parcours ».

Poste CNC virtuel, 26 décembre 2026 (bouton de l'accueil depuis la 1.8.1, version affichée à côté du nom) :
- unda/station.py : axes, zéro, broche, palpage, relevé et console. Toute règle de sécurité est ici, jamais dans la fenêtre.
- unda/desk.py : fenêtre du poste. unda/rehearsal.py : correction FIKA d'un relevé simulé, dans un processus et un dossier temporaires.
- unda/style.py impose Adwaita comme base : ne jamais dépendre du thème du PC. Contrôle : tests/ui_theme.py.

Étape 2, 26 décembre 2026 (menu Plus, « Lire la vraie CNC ») : lecture seule, accordée par Kiunda, hors gravure et broche coupée.
- unda/reader.py : seul fichier qui ouvre le port, dans un processus séparé. Il n'écrit que les questions de `ASK`. Ne rien y ajouter
  sans accord explicite : tout mouvement, zéro, déverrouillage ou réglage appartient à l'étape 3 ou après.
- unda/machine.py : fenêtre de lecture. tests/fake_port.py : faux port série. Aucun test n'ouvre un vrai port.
- unda/relief.py : relief du palpage et profondeur demandée, affichage seul. `WORKS` dans unda/desk.py : ordre, face et couleur des opérations.


## UndA 2.0.0 — poste relié à la vraie CNC, 26 décembre 2026

Accord de Kiunda du 26 décembre 2026 : l'application peut commander la vraie CNC, gravure comprise, quand Kiunda la lance et
confirme la connexion. Les règles ci-dessus restent entières pour l'agent et les tests : jamais de vrai port, faux port seulement.
- unda/driver.py : moteur réel, processus séparé, seul fichier qui commande un port. Tout ordre passe par unda/station.py.
  Fenêtre perdue ou figée : il se met en sécurité puis quitte. Ne jamais le tuer depuis la fenêtre.
- unda/remote.py : ce moteur vu par la fenêtre, mêmes noms que Station. unda/home.py : fenêtre principale, étend unda/desk.py.
- unda/app.py : version classique avec UGS, lancée par `UndA --classique`. Réglages settings.json et verrou unda.lock ;
  le poste a poste.json et poste.lock. Ne pas mélanger les deux.
- La simulation reste dans Plus → S'entraîner sans machine. unda/reader.py reste en lecture seule.
- Tests : tests/test_driver.py et tests/ui_home.py.

## UndA 2.1.0 — fenêtre souple et fichiers de toute origine, 26 décembre 2026

- unda/foreign.py : G-code d'autres logiciels réécrit dans le vocabulaire de `gcode.py`, ou refusé avec sa ligne. Ne rien deviner.
- unda/files.py : dossiers, ZIP et liste à l'écran. Un kit connu qui échoue à ses contrôles reste refusé, jamais ouvert en fichiers.
- Fichiers sans kit : usinés tels quels, dimensions confirmées une fois avant la vraie machine (`Home.start`).
- Fenêtre : au plus 960 × 530 au minimum, ARRÊTER, Pause et étape suivante hors de tout défilement. Tests : tests/ui_files.py.

## UndA 2.2.0 — archives, plaques et pas personnalisé, 26 décembre 2026

- unda/plates.py : plaque en cours, archives et `historique.csv` sous `poste/`. Ne jamais écraser ni supprimer une archive.
- `Station.blocked` : raison du refus de X et Y, affichée près des flèches. Tout refus doit être visible et journalisé (`!`).
- `Desk.in_order` : question avant un fichier déjà usiné ou hors de l'étape attendue. Formule FIKA inchangée.
- Tests : tests/test_plates.py et tests/ui_archive.py.
