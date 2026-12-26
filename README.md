# UndA 2.1.0

Poste de commande hors ligne pour graver, percer et découper des cartes sur une CNC GRBL 1.1, sous Linux.
UndA s’ouvre sur le poste CNC et commande la machine lui-même : axes, zéros, palpage, broche et parcours. Le port ne
s’ouvre qu’après une confirmation. UndA ouvre un kit, un ZIP, un dossier ou des fichiers G-code
d’autres logiciels, qu’il contrôle un par un avant de les proposer. **Plus → S’entraîner sans machine** ouvre une CNC virtuelle.
**UndA classique (UGS)** garde l’ancienne interface, avec son entrée de menu, ses réglages et ses sessions.
Rester à côté de la machine, arrêt d’urgence à portée de main : UndA ne remplace pas une sécurité matérielle.
Lire [le guide](docs/guide.html) et [le bilan](docs/ESSAIS.md).

![Interface UndA avec la grille de palpage](docs/interface.png)

## Périmètre du dépôt public

UndA fonctionne sans FIKA. Le mode autonome importe les kits signés
[unda.v1](docs/FORMAT.md), prépare UGS, lit le journal, contrôle les relevés
et génère les retours. Les kits FIKA R4 reconnus restent utilisables pour la
capture. La correction adaptative FIKA requiert une extension locale facultative.
Ni les mesures, ni les kits, ni cette extension ne sont publiés.

Le titre de la fenêtre reste **UndA** dans les deux langues. Le lot compact 0,18–0,33 mm S200 est reconnu. Dans **Settings → Interface**
ou **Réglages → Interface**, la ligne Version identifie la copie ouverte. Le choix
Système indique la langue détectée. Le raccourci du bureau et la commande
`unda` utilisent le même lanceur. Fermer les anciennes fenêtres avant la mise à jour.

## Démarrage depuis les sources

    ./UndA --doctor
    ./UndA
    ./UndA --classique

Réglages propose les thèmes système, clair et sombre, le français et l’anglais
avec détection automatique, la longueur de l’historique, le délai de chargement,
le chemin du lanceur UGS et le diagnostic de port. Préférences utilisateur
dans ~/.config/unda/poste.json pour le poste et ~/.config/unda/settings.json pour la version classique (ou XDG_CONFIG_HOME). Le diagnostic porte sur
ttyUSB et ttyACM. Il ne pilote pas la machine et ne change pas le port choisi
dans UGS. La correction assistée requiert pkexec, un agent d’authentification
graphique et setfacl. Elle vise le compte courant et ce branchement uniquement.
Le contrôle d’occupation par fuser est indicatif, limité aux processus visibles.
Références : [pkexec](https://polkit.pages.freedesktop.org/polkit/pkexec.1.html)
et [setfacl](https://manpages.ubuntu.com/manpages/noble/man1/setfacl.1.html).

## Licence

Le code original d’UndA est publié sous la [GNU General Public License,
version 3 uniquement](LICENSE) (GPL-3.0-only). Cette licence ne couvre pas
les composants externes absents du dépôt, notamment le moteur FIKA et UGS.

## Installation du paquet Lubuntu

Suivre [INSTALLATION.md](docs/INSTALLATION.md). Le ZIP privé de transfert peut inclure UGS et le moteur local.
La pause batterie exige le pilotage actif et une coupe compatible. La reprise exige une confirmation manuelle.
L'installation crée ~/.local/lib/unda/2.1.0, ~/.local/bin/unda et
~/.local/share/applications/unda.desktop sans remplacer d’existants.
Les données sont séparées dans ~/.local/share/unda. Revenir au menu FIKA
seulement après arrêt sûr, fermeture des applications et contrôle du profil.
Ne pas réutiliser les mesures d’une autre session.

## Scripts historiques de diagnostic

Les quatre scripts de la clé PINOS et leurs notices sont conservés dans
[tools/diagnostics/](tools/diagnostics/README.md) pour une future intégration.
Deux scripts peuvent modifier le profil UGS ; consulter la notice avant toute utilisation.

## Développement

Le paquet par défaut exclut le moteur facultatif, même si engine/ est présent.
Les tests unitaires ne nécessitent ni UGS ni carte. Les tests graphiques utilisent
un écran virtuel. Les deux chemins ZIP sont requis uniquement pour le rejeu R4 et l’interface.
`tests/run.sh` lance tous les contrôles hors machine ; UGS_ROOT et javac activent celui de l’extension.

    ./UndA --doctor
    /usr/bin/python3 -B -m unittest discover -s tests
    sh tests/run.sh cheminV2.zip cheminV3.zip
    /usr/bin/python3 -B tests/replay.py cheminV2.zip cheminV3.zip
    xvfb-run -a /usr/bin/python3 -B tests/ui.py cheminV2.zip cheminV3.zip
    /usr/bin/python3 -B package.py

Pour conserver la correction privée, assembler localement les sources autorisées
vérifiées par empreinte. Cette variante ne doit pas être redistribuée implicitement.

    /usr/bin/python3 -B prepare.py ../Projet_FIKA
    /usr/bin/python3 -B package.py --with-engine

Depuis une version 1.0.0, 1.1.0, 1.1.1, 1.1.2, 1.2.0, 1.2.1, 1.3.0, 1.3.1, 1.3.2 ou 1.3.3 standard, utiliser sh install.sh --upgrade avec le même
type de paquet. Si le bureau garde en mémoire une ancienne commande, lancer
`sh install.sh --repair-launchers` depuis les sources correspondant à la 2.1.0.
Les anciens lanceurs standard des versions 1.0.0, 1.1.0, 1.1.1, 1.1.2, 1.2.0, 1.2.1, 1.3.0, 1.3.1, 1.3.2 et 1.3.3 suivent désormais
~/.local/bin/unda. Pour ouvrir volontairement une de ces versions, utiliser
le fichier UndA-original de son dossier. Les lanceurs personnalisés restent intacts.

Pour le test UGS réel sur poste déconnecté de la machine, avec Xvfb,
xwininfo, cc, en-têtes X11 et le chemin UNDA_UGS défini :

    tests/ugs.sh cheminV2.zip cheminV3.zip

Emploi réservé à un environnement de test hors matériel. Le test lance et
ferme UGS en écran virtuel et répertoire utilisateur temporaire. Il ne palpe
pas. La cible Lubuntu n’a pas besoin des outils de développement.

Le module local `unda/UndaLink.java` utilise les interfaces d’UGS 2.1.27 pour la session ouverte. Pause et Play sont proposés activés dans la confirmation de chaque lancement et restent désactivables. Avec un kit de développement Java 17, exécuter `sh tests/build_link.sh` pour reconstruire `unda/unda-link.jar`. Pour vérifier le décodeur sans matériel, définir UGS_ROOT vers le répertoire ugsplatform-linux-x64 puis utiliser

    sh tests/test_link.sh

Lire les conditions et limites de Pause et Play dans [INSTALLATION.md](docs/INSTALLATION.md#6-pause-et-play-avec-ugs).
