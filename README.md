# UndA 1.0.0

Assistant graphique hors ligne pour Universal Gcode Sender (UGS) sous Linux.
Les mesures restent locales. Aucun accès au port série, aucun ordre machine.
Lire [le guide](docs/guide.html) et [le bilan](docs/ESSAIS.md).

![Interface UndA avec la grille de palpage](docs/interface.png)

## Périmètre du dépôt public

Ce dépôt contient l’interface, les contrôles d’import, la gestion des sessions
et les tests d’UndA. Le moteur de calcul FIKA est une dépendance externe
requise dès le démarrage. Un clone seul ne permet donc pas de lancer UndA
ni sa suite de tests. La section Développement explique comment assembler
le moteur si vous disposez des sources FIKA autorisées.

Les kits de circuits, les mesures, les journaux et le paquet Lubuntu
contenant le moteur ne sont pas publiés dans ce dépôt.

## Licence

Le code original d’UndA est publié sous la [GNU General Public License,
version 3 uniquement](LICENSE) (GPL-3.0-only). Cette licence ne couvre pas
les composants externes absents du dépôt, notamment le moteur FIKA et UGS.

## Installation du paquet Lubuntu

Transférer le tar.gz et son .sha256, puis depuis leur dossier sur Lubuntu
avec un compte ordinaire, sans sudo :

    sha256sum -c UndA-1.0.0-Lubuntu.tar.gz.sha256
    tar -xzf UndA-1.0.0-Lubuntu.tar.gz
    cd UndA-1.0.0-Lubuntu
    sh install.sh
    ~/.local/bin/unda --doctor

Poursuivre uniquement si l’empreinte est correcte. Le contrôle interne vérifie
les fichiers extraits. Le paquet ne contient ni UGS, ni Java, ni kit de circuit,
ni mesures. Aucun téléchargement au lancement. Prévoir Python système 3.10+
avec python3-gi, gir1.2-gtk-3.0 et le lecteur SVG de GdkPixbuf, et pour la
vérification des futurs exports signés, openssl. Sur le poste cible, vérifier
la disponibilité de ces paquets avant installation. Aucune installation système
automatique. Le lanceur UGS Linux 2.1.27 doit être exactement la distribution
testée. Chemins recherchés dans ~/Applications/UGS/ugsplatform-linux-x64,
~/Applications/ugsplatform-linux-x64, ~/.local/share/pack-electronique et PATH.
Si nécessaire, définir UNDA_UGS avec le chemin absolu de bin/ugsplatform.
Ouvrir et refermer UGS une fois sans machine pour créer les préférences.

L'installation crée ~/.local/lib/unda/1.0.0, ~/.local/bin/unda et
~/.local/share/applications/unda.desktop sans remplacer d’existants.
Les données sont séparées dans ~/.local/share/unda. Revenir au menu FIKA
seulement après arrêt sûr, fermeture des applications et contrôle du profil.
Ne pas réutiliser les mesures d’une autre session.

## Développement

Dans un clone local, assembler le moteur depuis les scripts du projet FIKA
autorisé. Ils sont comparés aux empreintes dans unda/engine.json puis copiés
sans modification hors Git. Le paquet final fonctionne sans le dépôt source.

    /usr/bin/python3 -B prepare.py ../Projet_FIKA
    ./UndA --doctor
    /usr/bin/python3 -B -m unittest discover -s tests
    /usr/bin/python3 -B tests/replay.py cheminV2.zip cheminV3.zip
    xvfb-run -a /usr/bin/python3 -B tests/ui.py cheminV2.zip cheminV3.zip
    /usr/bin/python3 -B package.py

Pour le test UGS réel sur poste déconnecté de la machine, avec Xvfb,
xwininfo, cc, en-têtes X11 et le chemin UNDA_UGS défini :

    tests/ugs.sh cheminV2.zip cheminV3.zip

Emploi réservé à un environnement de test hors matériel. Le test lance et
ferme UGS en écran virtuel et répertoire utilisateur temporaire. Il ne palpe
pas. La cible Lubuntu n’a pas besoin des outils de développement.
