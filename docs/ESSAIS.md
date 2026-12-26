# UndA 2.2.0 — 26 décembre 2026, archives, plaques et déplacements

**Premier essai sur la vraie CNC, à vide, broche arrêtée. Aucune coupe ni palpage réel.** Les tests automatiques restent sur
un faux port relié à la CNC virtuelle.

- Vraie CNC (GRBL 1.1f, X et Y sur quelques centimètres, Z de 3 mm vers le haut) : 30 contrôles sur 31. Connexion et réglages,
  pas de 0,01 à 10 mm en X et Y, clics rapides, ARRÊTER pendant un déplacement et pendant un parcours, position gardée, zéros,
  arcs, 500 petits segments, ralenti, Pause à Z10 et Play. Retour au point de départ, au millième affiché.
- Le contrôle manqué : « Maintenir » puis lâché, arrêt affiché 4,13 mm plus loin pour une limite d'essai fixée à 4 mm. Une seconde
  d'appui avance d'environ 10,4 mm : ne pas utiliser « Maintenir » près d'un obstacle.
- Non essayés sur la vraie CNC : broche, sonde, palpage, gravure, et la fenêtre 2.2.0 elle-même (son moteur l'a été).
- Déplacements qui « ne marchaient pas » : trois refus étaient presque invisibles. Après une descente sans zéro Z, X et Y
  attendent que Z remonte de 1 mm ; une descente se fait à 60 mm/min et les clics suivants attendent ; le sixième clic en
  attente était perdu sans message. La raison est maintenant affichée à côté des flèches, avec un bouton pour remonter,
  et chaque refus est écrit dans la console et le journal (`!`). Les règles de sécurité ne changent pas.
- Pas personnalisé : bouton « Autre », de 0,01 à 50 mm, gardé d'une ouverture à l'autre. Un clic vers le bas ne dépasse
  jamais 10 mm.
- Formule adaptative : inchangée. Sur un relevé réel de 110 points, la 1.7.1 et le poste donnent les mêmes mouvements pour les
  deux faces des cartes V2 et V3 du lot 13. Seul un commentaire (nom du relevé) diffère.
- Archives dans `~/.local/share/unda/poste/archives` : une gravure corrigée finie y part avec son relevé et sa fiche ; un nouveau
  calcul archive d'abord le précédent ; les autres fichiers finis y sont copiés. `historique.csv` garde une ligne par lancement.
- Plaques : « Nouvelle plaque » dans le menu de la carte remet toutes les étapes à faire et garde les archives. Les étapes
  finies d'une plaque sont retrouvées après la fermeture.
- Mauvais fichier : une question précède le lancement d'un fichier déjà usiné sur cette plaque, ou qui n'est pas l'étape
  attendue. Essais : `tests/test_plates.py` et `tests/ui_archive.py`.
- Limites : UndA ne voit pas quelle plaque est posée ; il se fie à « Nouvelle plaque ». Les fichiers sans kit n'ont pas
  d'ordre attendu, et leur suivi s'efface à la fermeture.

# UndA 2.1.0 — 26 décembre 2026, fenêtre souple et fichiers de toute origine

**Aucun essai sur la vraie CNC.** Tout est joué sur un faux port relié à la CNC virtuelle.

- Fenêtre : elle demandait 1179 × 738 au minimum et débordait sur un écran de 1366 × 768 une fois les barres du bureau
  retirées. Elle descend à 780 × 501, s'agrandit seule sur un petit écran et le dessin suit la place disponible.
  ARRÊTER, Pause et l'étape suivante restent visibles sans défiler ; seule la colonne de droite défile.
- Tailles essayées : 800 × 531, 960 × 530, 1024 × 531, 1300 × 699, 1366 × 768 et 1920 × 1000, en clair ou en sombre.
- Fichiers : kit, ZIP, dossier ou plusieurs G-code (.ngc .gcode .nc .tap .cnc .gc .g), menu Récents, Ctrl+O, glisser-déposer.
  La liste montre dimensions, profondeur, durée et broche ; un fichier refusé y affiche sa raison et ne peut pas être lancé.
- Traduction vers le vocabulaire strict (`unda/foreign.py`) : pouces, déplacements relatifs, arcs en R, cycles de perçage,
  retour machine remplacé par une montée à Z10, un travail par fraise. Un fichier déjà strict est envoyé sans changement.
  Refusés : variables, autre origine que G54, rotation inverse, correction de rayon, fichier d'imprimante 3D.
- Consigne S absente ou au-dessus de 1000 : remplacée par le réglage de broche, et annoncée avant le premier lancement.
- Un kit connu dont les contrôles échouent est refusé, jamais ouvert comme de simples fichiers.
- Limites : les fichiers sans kit sont usinés tels quels, sans palpage ni suivi du relief. Fichier entier à moins de 200 mm
  de X0 Y0. Les exemples sont écrits pour les tests : aucun export réel de FlatCAM ou de Fusion n'a encore été essayé.

# UndA 2.0.0 — 26 décembre 2026, poste relié à la vraie CNC

**Aucun essai sur la vraie CNC : aucun adaptateur USB n'était branché.** Tout est joué sur un faux port série relié à la
CNC virtuelle, par le même programme que celui qui ouvrira le vrai port.

- UndA s'ouvre sur le poste CNC. L'ancienne interface devient « UndA classique (UGS) » : entrée de menu, réglages, sessions
  et verrou séparés. Le poste a son fichier `poste.json`, créé avec le thème, la langue et le port de l'ancien.
- Le moteur tourne dans un processus séparé de la fenêtre (`unda/driver.py`). Cas joués : programme entier, Pause et Play,
  STOP, fenêtre tuée, session fermée, fenêtre figée (coupe mise en pause après 10 s, déplacement maintenu arrêté après
  0,4 s), câble débranché, carte muette, erreur dans le moteur, réglages différents, carte lente à démarrer.
- Fenêtre perdue pendant une coupe : le moteur finit les mouvements déjà reçus, monte à Z10, arrête la broche et quitte.
- Réglages de la CNC différents de l'atelier : connexion refusée. Pas, vitesses, accélérations et butées peuvent être
  acceptés après confirmation ; unités, laser et échelle de broche, jamais.
- Relevés, fichiers corrigés et journaux sont gardés dans `~/.local/share/unda/poste`.
- Limites : câble débranché, le PC ne peut plus arrêter la broche, seul l'arrêt d'urgence le peut. Parasites de la sonde, pas
  perdus et effort de coupe ne sont pas simulés. La découpe ne suit pas le relevé. L'historique des opérations s'efface à
  la fermeture, et les zéros sont à refaire à chaque connexion.

# UndA 1.8.1 — 26 décembre 2026, accueil

Le poste CNC virtuel a son bouton sur l'accueil et la version est affichée à côté du nom. Un second clic rouvre le
même poste, avec ses zéros et ses opérations finies. Aucun changement pour UGS, les kits ou la correction.

# UndA 1.8.0 — 26 décembre 2026, étape 2 (lecture de la vraie CNC) et animations

**Aucun essai sur la vraie CNC : aucun adaptateur USB n'était branché.** La lecture est testée sur un faux port série
relié à la CNC virtuelle.

- Lecture : tous les octets écrits par le lecteur sont contrôlés. Seules les questions `?`, `$I`, `$$`, `$#` et `$G` sortent.
  Cas joués : redémarrage à l'ouverture ou pendant la lecture, carte qui ne redémarre pas, machine en mouvement (seul `?` est
  envoyé), alarme (jamais déverrouillée), silence, port qui n'est pas un port USB, fermeture de la fenêtre.
- L'ouverture du port peut redémarrer la carte et faire perdre sa position. Le lecteur le détecte s'il reçoit l'accueil de
  GRBL, il ne peut pas l'empêcher.
- Palpage : relief tiré des hauteurs mesurées, très agrandi, facteur écrit sur l'image. Profondeur demandée = surface
  mesurée − Z du fichier corrigé. Ce sont des illustrations 2.5D, pas une simulation de coupe.
- Opérations : trous de retournement, gravures, perçages et découpe gardent chacun leur couleur et un signe ✓ (`tests/ui_works.py`).
  Dans cet essai, les deux gravures sont déclarées finies ; `tests/ui_desk.py` en lance une vraie sur la CNC virtuelle.
- Origine : après le zéro Z, un relevé, un contrôle ou un parcours, une fenêtre propose X0 Y0 Z10, ou de fixer X et Y s'ils manquent.
- Limites : ces nouveautés sont dans le poste virtuel seulement. L'historique des opérations s'efface à la fermeture du poste.
  La découpe ne suit pas encore le relevé.

# UndA 1.8.0 — 26 décembre 2026, poste CNC virtuel et thèmes

Menu « Plus », « Poste CNC virtuel » : axes, broche, zéro, palpage, relevé, parcours, console et pannes, sur la CNC virtuelle seulement. Aucun port ouvert.

| Fonction | UGS 2.1.27 | Poste UndA |
|---|---|---|
| Descente à la main | continue après un contact | s'arrête au contact |
| Déplacement X/Y | permis à toute hauteur | refusé sous 1 mm, ou après une descente si Z est inconnu |
| Zéro Z | deux contacts, second retenu | deux contacts concordants à 0,02 mm, sinon zéro inchangé |
| Relevé | un contact par point, abandonné en cas d'erreur | points douteux remesurés, premier point recontrôlé à la fin, reprise après arrêt |
| Fraise changée | rien | zéro Z oublié, relevé contrôlé sur trois points |
| Broche | bouton direct | refusée si la pince touche, sous 1 mm, ou sans confirmation |
| Console | commande libre | lecture, G0, G1, M3 S, M5, avec les mêmes règles que les boutons |

Essais : 150 suites de 60 actions au hasard, arrêt pendant chaque action, pannes pendant le palpage. Aucun déplacement dans le cuivre broche arrêtée, aucune position perdue par UndA. Chaîne complète sur une plaque virtuelle bombée de 0,30 mm : relevé de 110 points, correction FIKA, puis profondeur réelle du parcours de 0,251 à 0,417 mm pour le lot 13 (plafond 0,41) et de 0,081 à 0,144 mm pour le kit R4 (plafond 0,14). L'écart de 0,007 mm au plus vient de la surface entre deux points mesurés.

Thèmes : sept fenêtres identiques au pixel près sous cinq thèmes de PC, en clair et en sombre. Défaut corrigé : dans le choix d'un fichier, la colonne de gauche gardait les couleurs du PC et devenait illisible.

Limites : simulation seule. Parasites de la sonde, pas perdus, effort et délais USB non simulés. UndA ne voit pas une pince branchée qui ne touche rien : la confirmation reste humaine. Le contour 09 n'est pas encore corrigé par le relevé dans ce poste. Le moteur tourne encore dans la fenêtre.

Contrôles : `tests/test_station.py`, `tests/ui_desk.py`, `tests/ui_theme.py`.

# UndA 1.8.0 — 26 décembre 2026, étape 1 d’UndA autonome

CNC virtuelle (règles de GRBL 1.1), moteur d’envoi et vue animée du parcours. Menu « Plus », « Simuler un parcours ». Aucun port ouvert : le moteur ne contient aucun code de port et ne reçoit que la CNC virtuelle.

- Lecture : 472 parcours des kits FIKA acceptés. G20, G91, G92, G10, sonde, hors limites et fichier coupé refusés.
- Rejeu du fichier corrigé de face B (22 724 lignes, 131 min simulées) avec 25 pauses, et des étapes 00, 01, 06, 07 et 09 du lot 13 V3 avec 1 à 6 pauses selon leur durée : tous terminés, retour au même point. Fraise à Z10 et broche arrêtée 8 à 9 s en moyenne après le clic, 11 s au pire.
- Pannes simulées : câble, silence, courant coupé, redémarrage, alarme, ligne abîmée, réponse perdue, réglages différents. Plus rien n’est envoyé ensuite. Pour une ligne abîmée ou une réponse perdue, la fraise est d’abord levée.

Limites : pas perdus, efforts de coupe, parasites et palpage non simulés. Temps de réponse USB non simulé. Câble coupé, le PC ne peut plus arrêter la broche : arrêt d’urgence nécessaire. Le moteur tourne encore dans la fenêtre ; le séparer avant tout port réel. Aucun essai sur la CNC.

Contrôles : `tests/test_virtual_cnc.py`, `tests/test_sender.py`, `tests/test_toolpath.py`, `tests/ui_simulation.py`.

# UndA 1.7.1 — 25 décembre 2026, découpe des plaques de 2 mm

Reconnaît le lot 13 dont l'étape 09 descend à 2,0 mm : contour en huit passes de 0,25 mm (avant 2,3 mm), ponts à 1,5 puis 2,0 mm (avant 1,5 mm). Trajets XY, avances, cuivre et perçages identiques. L'ancien lot 13 reste reconnu avec son contour à 2,3 mm. Le contour corrigé par le palpage de la face B est vérifié contre la profondeur déclarée par le kit.

Limite : aucune marge sous une plaque de 2 mm. Plus épaisse, ou zéro trop haut, elle reste attachée. Au second tour des ponts, la carte peut se libérer. Aucun essai avec UGS ouvert ni avec la CNC.

# UndA 1.7.0 — 25 décembre 2026, audit de sécurité

Attaques menées dans un compte temporaire, avec un faux UGS. Aucune machine ni aucun port utilisés.

| Attaque | Avant | 1.7.0 |
|---|---|---|
| Module précompilé falsifié dans `engine/__pycache__` | exécuté | ignoré |
| Module ajouté dans `engine/` (`argparse.py`) | exécuté | ignoré |
| Fichier ajouté dans le paquet, sommes de contrôle inchangées | installé | installation refusée |
| Annuaire ZIP de 27 Mo (540 000 entrées) | 4,3 s et 159 Mo de mémoire | refusé avant lecture |
| Kit mal formé | refusé, message technique | refusé, message lisible |
| Kit signé demandant Z−1000 ou une vitesse excessive | accepté | refusé (Z ±10 mm, 100 et 2000 mm/min) |
| Fichier `/tmp` à ligne géante | diagnostic ralenti de 5 s | lignes et tailles bornées |
| Nom du compte dans les journaux du diagnostic | copié | remplacé par `~` |

Déjà bloqués avant l'audit : chemins qui sortent du dossier, liens et tubes dans un ZIP, bombe de décompression, signature fausse ou copiée d'un autre kit, kit non signé, mesure `nan`, infinie ou hors limites, réponses truquées de la liaison UGS, Play sur un état périmé, lien piégé sur la clé.

Limites : un programme lancé sous le même compte Linux peut modifier UndA lui-même. Un paquet et ses sommes de contrôle remplacés ensemble sur la clé ne sont pas détectés, faute de signature. Le contenu des dépôts tiers et du site FIKA n'a pas été attaqué. Tests : `tests/test_security.py`.

# UndA 1.6.9 — 25 décembre 2026

Lot 13 `015_CAP041_BOMBE_S180_2PASSES` (V2 et V3) reconnu. Parcours du lot 12, formule `V2_BOW_015_CAP041` : l'ajout croît avec la hauteur lissée du bombé, plancher 0,10 mm si la plaque est vraiment bombée, 0,26 mm à partir de 0,20 mm de bombé. Jamais moins que la formule précédente, plafond total inchangé à 0,41 mm. Les anciens lots donnent un résultat identique sur 13 relevés réels.

Relevé de la face B du 4 octobre (horloge du PC d'atelier), avant puis après : minimum 0,17 puis 0,26 mm, moyenne 0,25 puis 0,35 mm, maximum 0,29 puis 0,41 mm. Calcul : aucune piste coupée jusqu'à 0,40 mm de largeur de sillon, pistes de 1,2 mm au minimum.

Photo de la face B comparée au parcours : le trait X86, le moins profond (0,17 à 0,21 mm), est mal gravé. Mais deux traits distants de 3 mm (Y−17 et Y−14,5), même hauteur et même profondeur demandée (0,26 mm), ont un rendu opposé ; le mauvais a été gravé plus tard. La formule n'explique donc pas tout : fraise, pince, jeu de l'axe Z ou appui de la plaque restent à contrôler.

Diagnostic : choix clé ou PC à chaque fois, clé détectée au branchement, observation de l'opérateur, fichiers envoyés par UGS comparés au fichier corrigé, profondeur par zone, ordre des dernières actions. Rejoué sur les traces réelles PINOS : quatre envois identiques au fichier corrigé.

Contrôles hors machine OK. Aucun essai avec UGS ouvert, sur coupon ni avec la CNC.

# UndA 1.6.8 — 25 décembre 2026

Correction de hauteur : pour un kit FIKA, UndA laisse maintenant « Apply to G-code » désactivé dans UGS. Le fichier corrigé contient déjà la hauteur ; UGS ne doit pas l'ajouter une seconde fois. Le palpeur d'UGS 2.1.27 ne lit pas cette option (classes vérifiées). Les kits de capture sans moteur gardent Apply.

Deux alertes en lecture seule : fichier corrigé avec Apply coché (`TWICE`), fichier cuivre brut envoyé sans correction (`RAW`). Elles sont enregistrées dans la session (`ugs-ALERTE-*.json`) et ne commandent jamais la machine.

Nouveau `tools/diagnostics/diagnostic-gravure.sh` : lance l'ancien diagnostic inchangé, puis compare le fichier préparé par UGS au fichier corrigé. Appliqué aux retours PINOS, cinq gravures de face A comparables sont identiques au fichier corrigé. La face B trop légère du 25 décembre (Bus Reader V3, lot 11) a aussi reçu exactement son fichier corrigé, sans nouveau zéro après le palpage. Profondeur programmée sur la zone parcourue : 0,17 à 0,28 mm, moyenne 0,25 mm. La carte palpée est bombée (−0,02 à +0,49 mm). L'écart est donc physique : plaque qui fléchit, fraise qui remonte dans la pince ou pointe usée, à départager à l'atelier.

Contrôles hors machine OK. Aucun essai avec UGS ouvert ni avec la CNC.

# UndA 1.6.7 — 25 décembre 2026

Arrêt de broche indépendant du disque (`unda/control.py`) : les états sont enregistrés par un fil séparé. Un disque plein ou bloqué ne coupe plus et ne retarde plus le dialogue avec UGS entre l'arrêt des axes et celui de la broche. Play reste bloqué tant que l'état PARKED n'est pas enregistré. Tests isolés des données réelles (`tests/isolation.py`), commande unique `tests/run.sh`. 92 tests unitaires, 8 faces R4 rejouées, interface et extension OK. Aucun essai matériel.

Interface X-Ray Black 3.0 : une seule feuille de style et deux palettes (`unda/style.py`), ambre pour l’action, jade pour mesuré, cuivre pour un problème, toujours avec un signe ou un mot. Écran en trois étapes, carte de palpage vivante (`unda/probe_map.py`), reprise de la dernière carte en un clic, une seule confirmation avant UGS. Réglages en trois pages avec aperçu immédiat du thème. Nouveau logo.

« Surveillance avec Pause et Play » est activée au départ à la demande de Kiunda, modifiable dans les réglages et à chaque lancement. Un contrôleur incompatible ou une session en lecture seule ne se termine plus par « liaison perdue ». Contraste des textes testé à 7:1 au minimum. Captures de documentation : positions simulées. Aucun essai avec UGS ni avec la machine.

Bords de la grille contrôlés (`probe_review.edge_suspects`, seuil 0,07 mm) : un bord est comparé à ses voisins du bord et à la pente venant de l'intérieur ; il est suspect si les deux directions le contredisent dans le même sens. Sur 11 relevés réels PINOS (418 points de bord) : 0,030 mm au 99e centile, 0,060 mm au maximum, aucun refus nouveau. Faux contacts simulés sur ces mêmes relevés : 91 % détectés à −0,10 mm, 99,8 % à −0,15 mm, 100 % à −0,50 mm. Sous 0,07 mm, un défaut de bord peut encore passer.

Suivi : ligne de journal lue pendant son écriture, mesure illisible, points en trop, calcul en erreur ou ZIP de retour impossible ne l'arrêtent plus ; seul le relevé concerné est refusé. Les parcours à pauses programmées sont archivés comme le cuivre publié, si leur empreinte correspond au manifeste.

Lots FIKA : une fiche par lot dans `unda/kits.py`. Les 18 ZIP déjà reconnus donnent un résultat identique avant et après. Lot 12 ajouté (`015_CAP041_BOSS_S180_2PASSES`, V2 et V3). Rejeu synthétique des lots 11 et 12, V2 et V3 : audits PASS.

Extension Java : si UndA disparaît pendant un arrêt, elle termine seule l'arrêt de la broche (12 s au plus). Elle ne lance ni pause ni reprise d'elle-même. Vérifié avec l'analyseur d'états d'UGS 2.1.27 et des états synthétiques.

Pauses à 10 mm : fraise levée à Z10 avant M5 et M0, retour à la hauteur d'origine après M3. Intervalle de 2000 blocs : 8 arrêts sur la face A du Bus Reader V3, lot 12, calculée avec deux relevés réels. La pause d'un parcours ordinaire s'arrête toujours sur place, sans remontée.

Diagnostic : bouton unique, ZIP relu après écriture dans `UndA-diagnostic/` sur la clé (`unda/diagnostic.py`). Testé sur clé factice : pleine, retirée, protégée, absente. Lecture des vraies données de ce poste : sessions et profil UGS inchangés.

119 tests unitaires, interface, extension, lanceurs et rejeux OK. Aucun essai avec la CNC : Z10, broche et arrêt restent à qualifier hors matière.

# UndA 1.6.6 — 23 décembre 2026

Seuil de revue des points suspects porté de 0,04 à 0,06 mm (médiane des quatre voisins). Simulation sur 11 relevés réels PINOS : 3 relevés auparavant refusés passent (écarts 0,0435 à 0,046 mm), les 4 vrais pics (0,064 à 0,1195 mm) restent refusés. Le relevé réel 222106 (point X76 Y−78, 0,0435 mm) est désormais accepté et produit GRAVURE_ADAPTATIVE (audit PASS, max 0,3367 mm). Confirmation entre deux relevés propres conservée à 0,04 mm. Aucun essai matériel.

# UndA 1.6.5 — 23 décembre 2026

Reconnaissance du lot compact **0,15–0,41 bosses renforcées S180** (empreintes V2/V3), en plus des lots 0,15–0,33 S180/S200, 0,18–0,33 S200 et des précédents conservés. Le moteur local embarque `historic_cap_mm` (0,06..0,14) et la révision `V2_EDGE_SAG_BOSS_015_CAP041`. Aucun essai matériel.

# UndA 1.6.4 — 23 décembre 2026

Reconnaissance du lot compact **0,15–0,33 mm S180** (empreintes V2/V3), en plus du lot 0,15–0,33 S200 et des lots précédents conservés. Essais à vide/charge légère S150, S160 et S180 : GRBL a acquitté et tenu la consigne 30 s pour S180 sans alarme. Aucun essai de coupe.

# UndA 1.6.3 — 23 décembre 2026

Reconnaissance du lot compact **0,15–0,33 mm S200** (empreintes V2/V3), en plus des lots R4, 0,10–0,18, 0,12–0,18, 0,12–0,24, 0,12–0,24 S200 et 0,18–0,33 S200 conservés. Le moteur local embarque les profils explicites 0,15 mm (ajout 0..0,18, plafond total 0,33) et 0,18 mm (ajout 0..0,15, total 0,33). Aucun essai matériel.

# UndA 1.6.2 — 23 décembre 2026

Reconnaissance du lot compact **0,18–0,33 mm S200** (empreintes V2/V3), en plus des lots R4, 0,10–0,18, 0,12–0,18, 0,12–0,24 et 0,12–0,24 S200 conservés. Le moteur local embarque le profil explicite 0,18 mm (ajout 0..0,15, plafond total 0,33) et les plafonds 0,330 / 0,33010. Aucun essai matériel.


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
