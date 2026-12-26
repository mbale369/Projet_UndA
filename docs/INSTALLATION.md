# UndA 2.1.0 sur Lubuntu

Copier le ZIP sur le PC. Les commandes ci-dessous supposent un terminal ouvert dans son dossier. Utiliser le compte habituel. Débrancher la machine pour toute l’installation et les essais. Fermer UndA et Universal Gcode Sender (UGS), le logiciel qui pilote la machine.

## Mise à jour rapide (PC déjà équipé)

Depuis le dossier qui contient le ZIP, machine débranchée, UndA et UGS fermés :

```sh
nom=UndA-2.1.0-Lubuntu-FIKA
dossier=$(mktemp -d "$HOME/UndA-install.XXXXXX") &&
unzip -q "$nom.zip" -d "$dossier" &&
cd "$dossier/$nom" &&
sha256sum -c --quiet SHA256SUMS &&
sh install.sh --upgrade
```

Pour la version publique, remplacer la première ligne par `nom=UndA-2.1.0-Lubuntu`.

Si `--upgrade` refuse l’installation (lanceur modifié ou dossier mélangé), mettre les deux lanceurs de côté puis installer proprement. Ne pas supprimer les anciens dossiers de version.

```sh
mv ~/.local/bin/unda ~/.local/bin/unda.ancien
mv ~/.local/share/applications/unda.desktop ~/.local/share/applications/unda.desktop.ancien
sh install.sh
~/.local/bin/unda --doctor
```

Si le menu du bureau garde l’ancienne entrée, lancer une fois `sh install.sh --repair-launchers`. Le diagnostic doit afficher `UndA 2.1.0` et `UndA installation · OK`.

## 1. Préparer le poste

La version d’UGS fournie dans le paquet de transfert privé exige Linux x86_64. UndA exige Python 3.10 ou plus récent. Vérifier les versions et prévoir de la place pour le ZIP, son extraction et UGS.

```sh
uname -m
/usr/bin/python3 --version
df -h "$HOME"
```

Si les dépendances manquent, avec accès Internet et droits administrateur sur Lubuntu, installer les paquets suivants. Sans Internet, ils doivent déjà être présents. Seule cette étape utilise sudo.

```sh
sudo apt update
sudo apt install python3 python3-gi gir1.2-gtk-3.0 librsvg2-common unzip openssl libnotify-bin util-linux acl
```

## 2. Extraire et contrôler

Comparer la première empreinte avec celle du PC de départ, obtenue par un canal fiable. En cas de différence ou d’erreur, arrêter. Le contrôle interne détecte une copie défectueuse, il ne garantit pas l’origine du ZIP.

```sh
sha256sum UndA-2.1.0-Lubuntu-FIKA.zip
```

Dans le même terminal, sans réutiliser un ancien dossier, lancer les commandes suivantes. Pour la version publique, retirer `-FIKA` du nom et de la variable. Elle ne contient pas le moteur FIKA.

```sh
nom=UndA-2.1.0-Lubuntu-FIKA
dossier=$(mktemp -d "$HOME/UndA-install.XXXXXX") &&
unzip -q "$nom.zip" -d "$dossier" &&
cd "$dossier/$nom" &&
sha256sum -c --quiet SHA256SUMS && echo "Intégrité vérifiée"
```

Continuer uniquement après le message de réussite.

## 3. Préparer UGS si nécessaire

Le paquet 2.1.0 est léger : il ne contient pas UGS. Si UGS 2.1.27 est déjà reconnu, conserver son installation. Sur un PC sans UGS, copier `ugs-2.1.27-linux-x64.tar.gz` depuis le dossier extrait d’un paquet UndA 1.6.6 vers le dossier courant, puis installer dans un emplacement libre. Conserver toute installation existante. La [version officielle 2.1.27](https://github.com/winder/Universal-G-Code-Sender/releases/tag/v2.1.27) est aussi disponible séparément.

```sh
dest="$HOME/Applications/UGS"
racine="$dest/ugsplatform-linux-x64"
if [ -e "$racine" ] || [ -L "$racine" ]; then
    echo "Installation existante conservée dans $racine"
elif [ -f ugs-2.1.27-linux-x64.tar.gz ]; then
    mkdir -p "$dest" && tar -xzf ugs-2.1.27-linux-x64.tar.gz -C "$dest"
else
    echo "Archive UGS absente. Vérifier le dossier extrait."
fi
if [ -x "$racine/bin/ugsplatform" ]; then
    echo "Lanceur trouvé. Pour le test séparé, utiliser la commande ci-dessous."
else
    echo "Lanceur absent ou non exécutable. Vérifier le chemin."
fi
```

Si le diagnostic indique déjà UGS 2.1.27 et la présence du profil et du journal, passer directement à la mise à jour. Pour tester UGS seul ou initialiser son profil, machine débranchée et UGS fermé, exécuter séparément

```sh
"$HOME/Applications/UGS/ugsplatform-linux-x64/bin/ugsplatform"
```

Fermer ensuite UGS normalement avant de préparer une face. Si le programme est déjà ouvert, UndA ne peut pas modifier le profil en cours. À la préparation, UndA archive un verrou résiduel du compte dans ~/.ugsplatform après contrôle des processus. Si un processus Java ou UGS est actif, la préparation reste bloquée. Si le lancement seul échoue, conserver le message du terminal. Si UGS est ailleurs, sélectionner son fichier `bin/ugsplatform` dans les réglages.

## 4. Installer UndA

Choisir une seule commande, toujours depuis le dossier extrait. Pour une première installation, exécuter

```sh
sh install.sh
```

Pour mettre à jour une installation standard 1.0.0 à 1.6.8, exécuter

```sh
sh install.sh --upgrade
```

Si le programme refuse une installation personnalisée, conserver les fichiers en place. Ne pas forcer. Vérifier puis ouvrir depuis le menu UndA ou le terminal.

```sh
"$HOME/.local/bin/unda" --doctor
"$HOME/.local/bin/unda"
```

Vérifier la version 2.1.0, le chemin UGS et la présence du profil et du journal. Un port absent est attendu pendant le test hors machine. Les données restent dans `~/.local/share/unda`. Les kits des circuits sont séparés du logiciel. Si le diagnostic affiche une installation incomplète ou mélangée, ne pas copier des fichiers isolés d’une version à l’autre : réinstaller depuis un ZIP complet et vérifié.

## 5. Vérifier les fonctions disponibles

- Avec un ZIP FIKA V2 ou V3 R4 reconnu et le moteur présent, vérifier « Correction FIKA » et la grille. L’opérateur lance le palpage dans UGS. UndA contrôle le relevé, applique la correction adaptative et vérifie le cuivre, puis le contour sur B. Tout refus impose de contrôler les résultats. Lire le guide avant utilisation.
- Le format générique unda.v1 signé permet la capture contrôlée. Il ne produit pas de correction adaptative. « Étapes » conserve un repère manuel par kit, carte et face. Il ne valide aucune opération physique.
- Garder UndA ouvert. Toutes les cinq secondes, même fenêtre réduite, il consulte la batterie du PC. Après au moins cinq secondes de décharge confirmée hors secteur sous 60 %, il signale le risque, sauvegarde la sélection disponible et bloque une nouvelle préparation. Un secteur détecté ou indéterminé inhibe ces actions. À 60 % exactement, aucune alerte. Vérifier la présence du pourcentage et le changement d’état du chargeur hors machine. Si la batterie est indisponible, aucune détection fiable n’est possible.

## Deux entrées de menu

**UndA** ouvre le poste CNC, qui commande la machine lui-même. **UndA classique (UGS)** ouvre l’ancienne interface. Chacune a ses réglages. Un seul programme à la fois peut parler à la CNC : fermer UGS avant de connecter le poste.

## 6. Pause et Play avec UGS

**Fonction expérimentale, testée hors machine. Ce dispositif ne remplace pas un arrêt d’urgence.** Le taux de rotation transmis par GRBL est une consigne, sans preuve physique de l’arrêt ou de la vitesse réelle. Une coupure secteur de la machine peut survenir indépendamment de la batterie du PC.

- Dans la fenêtre de préparation, vérifier la carte et la face. L’interrupteur « Surveillance avec Pause et Play » est activé au départ. Le désactiver pour le suivi du palpage seul, ou changer ce choix initial dans Réglages, page Palpage. « Ouvrir UGS » applique le profil et ouvre le fichier. « Annuler » interrompt toute la préparation. L’extension locale est chargée uniquement dans UGS 2.1.27 lancé par UndA. Une instance ouverte séparément reste indépendante.
- Garder UndA en marche. Les boutons sont indisponibles sans liaison, sans envoi en cours ou sans confirmation compatible de GRBL 1.1 avec broche horaire pilotée et état périodique. Pas de pause du palpage ou des déplacements manuels. Si le statut est inconnu, contrôler UGS et la machine.
- Dans un parcours ordinaire, **Pause** suspend l’envoi et demande le maintien des axes. Une fois l’immobilisation signalée, UndA demande une seule fois la coupure de broche. La position retenue est celle de fin de décélération. Aucun retour à 00 ou dégagement Z. Ne pas déplacer les axes, changer d’outil ou utiliser en parallèle les commandes de reprise d’UGS.
- Sous 60 % en décharge et avec l’absence de secteur confirmée pendant au moins cinq secondes, le même mécanisme demande la pause. Le secteur présent ou indéterminé inhibe le déclenchement. Brancher le chargeur ne relance jamais la coupe.
- Dans un parcours ordinaire, **Play** est désactivé. Le dégagement Z et le redémarrage de broche hors matière ne sont pas confirmés. Après pause ou coupure, ne pas reprendre le flux en attente : arrêter en sécurité, vérifier la position physique et le repère, puis préparer une reprise contrôlée. Les états ugs-STOPPING, ugs-SPINDLE et ugs-HELD conservent respectivement la position signalée lors de la demande et après décélération. Ces positions ne constituent pas un certificat de déplacement réel. Si les états GRBL cessent de se renouveler pendant un envoi contrôlé, UndA demande la suspension de l’envoi UGS et verrouille sa reprise. Une alimentation moteur coupée peut rester invisible à GRBL si son électronique demeure alimentée. Dans ce cas, un interverrouillage matériel du signal de défaut ESP32 vers le contrôleur est nécessaire.
- Après perte de liaison, redémarrage, défaut ou coupure, aucune reprise depuis le disque. Les fichiers ugs-*.json dans la session conservent les états observés pour diagnostic seulement. La fermeture d’UndA ne provoque pas d’arrêt. Si UndA disparaît pendant un arrêt déjà commencé, l’extension termine seule l’arrêt de la broche, sans jamais reprendre.

Références du contrôleur [commandes GRBL 1.1](https://github.com/gnea/grbl/wiki/Grbl-v1.1-Commands) et [états GRBL 1.1](https://github.com/gnea/grbl/wiki/Grbl-v1.1-Interface).

### Parcours avec pauses programmées (expérimental)

Les nouveaux kits compacts FIKA S200 sont reconnus. Le redémarrage M3 conserve la consigne S200 du parcours. La capacité à couper à S200 doit être validée sur coupon. En l’absence de capteurs de fin de course et de référencement de la CNC 1830, le stationnement natif GRBL est indisponible ; seuls les points programmés sont proposés.

Après un audit cuivre PASS, choisir **Pauses à 10 mm** sous le résultat, ou **Plus → Préparer les pauses à 10 mm** pour désigner un fichier `*_CONTROLE_OPERATEUR.gcode`. UndA crée une copie `*_Z10_PAUSES_UNDA.gcode` et son manifeste, à garder ensemble. L'original reste intact.

À chaque arrêt : la fraise sort du cuivre, monte à **Z10**, la broche s'arrête et la gravure attend Play. Après Play : la broche redémarre à Z10, la fraise revient à sa hauteur d'origine et le parcours continue. Un arrêt est placé au premier retrait vertical après 2000 blocs de coupe, soit 6 à 15 arrêts par face selon la carte et le lot. **Tous ces arrêts sont imposés**, même sans demande. Pause attend le prochain point et ne remplace pas l'arrêt d'urgence.

Avant la première utilisation : vérifier hors matière que Z10 est libre et que la broche s'arrête et repart. Dans UGS, effacer la carte de hauteur et décocher Apply avant d'ouvrir cette copie. Les fichiers à pauses créés par une version précédente (arrêt à environ 5 mm) ne donnent plus accès à Play dans UndA : recréer la copie.

Play dans UndA est disponible seulement si UGS signale un M0 marqué, un maintien terminé, la broche commandée à l'arrêt et les coordonnées attendues du point programmé. L'opérateur confirme le dégagement, le repère et l'alimentation avant chaque reprise. En cas de coupure, d'état périmé ou de mouvement imprévu, arrêter et revalider physiquement ; aucune reprise depuis un fichier de diagnostic. Les essais logiciels ne prouvent pas que la fraise a effectivement atteint le point. Qualification hors matière sur la CNC obligatoire. Les parcours non préparés conservent le blocage Play de la version précédente.

## Diagnostic sur clé USB

Quand une clé est branchée, UndA la signale et propose d'y enregistrer le diagnostic. Jamais pendant une coupe. Le bouton **Diagnostic** ouvre la même fenêtre : dire en un choix comment est la gravure (facultatif), puis choisir la clé ou « Sur ce PC, dans Documents ». Une clé branchée pendant que la fenêtre est ouverte apparaît seule.

Faire le diagnostic **avant d'éteindre le PC** : UGS efface au redémarrage le fichier vraiment envoyé à la machine.

Le fichier `UndA-diagnostic/UndA-diagnostic-DATE.zip` contient un `RAPPORT.txt` lisible, les 20 dernières sessions, les relevés, les audits, le cuivre corrigé, les fichiers envoyés par UGS et la fin de ses journaux. Le rapport dit si UGS a changé la hauteur, la profondeur demandée par zone et l'ordre des dernières actions. Attendre « enregistré et vérifié », puis éjecter la clé.

Lecture seule : aucun réglage UGS modifié, aucun port ouvert. Le bouton attend la fin d'une coupe suivie par UndA. Si la clé est pleine, protégée ou retirée, la copie reste dans `~/.local/share/unda/UndA-diagnostic`. Les fichiers peuvent contenir des chemins de ce PC : garder ce ZIP privé.

## Fichiers du workflow et relevé

Après avoir lancé UGS depuis UndA, ouvrir les parcours depuis le dossier de la session UndA. Les étapes 00 à 10 organisent le travail de l’opérateur. Le suivi attend le fichier cuivre RAW de la carte sélectionnée, dans 02 pour A ou 04 pour B. La grille peut être commune aux deux faces. Chaque face exige son propre relevé. Le calcul est associé au fichier confirmé par UGS et se termine après le relevé. Pour une nouvelle tentative, préparer une nouvelle session. Les relevés partiels conservés à des fins de diagnostic ne servent pas à la correction.

## Détecter la face dans UGS

Ouvrir dans UGS le RAW cuivre du workflow FIKA que tu utilises, dans 02 pour la face A ou 04 pour la face B. UndA compare le parcours et le profil au kit avant de publier dans GRAVURE_ADAPTATIVE à côté de ce RAW. Si tu ouvres le RAW depuis le dossier de session UndA, les résultats restent dans cette session. Tu peux passer d’une face à l’autre dans UGS. Si tu changes de carte, vérifier que la grille affichée dans UGS convient à la nouvelle carte avant le palpage. UndA contrôle la grille avant de calculer.

Le seuil de revue des points suspects est fixé à 0,06 mm à l’intérieur de la grille et à 0,07 mm sur ses bords. Un écart local de 0,0435 mm ne bloque plus ; les pics réels (au-delà de 0,06 mm) restent refusés, et la confirmation entre deux relevés propres garde sa tolérance de 0,04 mm. Le contrôle de qualité n’est pas abaissé. Un relevé complet refusé est désormais conservé avec sa carte brute, sa carte de référence prudente et son JSON de contrôle. Un pic bas isolé peut être relevé dans la carte de référence par prédiction sur ses huit voisins, sans modifier la carte brute et sans jamais augmenter la profondeur sous la surface mesurée. Les pics hauts, les défauts de grille et les écarts multiples restent bloquants. La référence prudente est copiée avec le rapport et signalée dans le statut. Un relevé refusé affiche explicitement qu’aucun G-code n’a été généré. La confirmation demande toujours deux relevés propres concordants ; un seul relevé suspect peut les séparer dans une fenêtre de trois. Si le RAW ouvert dans UGS n’appartient pas au kit importé, UndA le signale au lieu de rester silencieux.

Après la fin confirmée d’une gravure du parcours publié, UndA range les résultats dans archives/GRAVURE_ADAPTATIVE de la face. La publication et l’archivage sont inscrits dans les JSON de publication et dans le marqueur de la correction archivée. Les ZIP de retour se trouvent dans ~/.local/share/unda/retours et contiennent aussi les relevés complets refusés.

## Relevé local du Bus Reader V3, face A

Garder UndA en suivi avec le RAW de la face A reconnu. Dans AutoLevel, saisir la fenêtre locale à la place des bornes XY habituelles. X de 96 à 102, Y de −52 à −44, pas de 2 mm. Vérifier la zone et les dégagements dans le même repère avant de lancer le palpage. Ce relevé comporte 20 points. Conserver les réglages Z validés et le montage. Garder Apply to G-code décoché.

À la fin, le message « Palpage local enregistré » confirme la copie des mesures. Le rapport et le fichier XYZ se trouvent dans `mesures-locales/` du retour ZIP, sous `~/.local/share/unda/retours`. La grille locale sert à examiner la zone près du support. Elle ne produit pas de G-code. Le calcul habituel exige toujours la grille complète et ses audits. Pour revenir au scan complet, restaurer le profil de la face.

## Kits compacts FIKA V2 et V3

Importer directement les ZIP CNC compacts 010_CAP018 (0,10 mm nominal, .08 mm d’ajout, plafond 0,18 mm) ou 012_CAP018 (0,12 mm nominal, 0,06 mm d’ajout, plafond 0,18 mm) ou 012_CAP024 (0,12 mm nominal, 0,12 mm d’ajout avec compensation d’enfoncement bornée, plafond 0,24 mm). Le nouveau lot 018_CAP033_S200 (0,18 mm nominal, 0,15 mm d’ajout avec compensation d’enfoncement bornée, plafond total 0,33 mm, broche S200) est reconnu par sa propre empreinte et son profil explicite. Le lot 015_CAP033_S200 (0,15 mm nominal, 0,18 mm d’ajout avec compensation d’enfoncement bornée, plafond total 0,33 mm, broche S200) est aussi reconnu par sa propre empreinte et son profil explicite. Le lot 015_CAP033_S180 (même profil 0,15–0,33, broche S180) est aussi reconnu par sa propre empreinte. Le lot 015_CAP041_BOSS_S180 (profil bosses renforcées, nominal 0,15, ajout 0..0,26, plafond total 0,41, broche S180) est reconnu par sa propre empreinte et ses contrôles de bornes. Le lot 12, 015_CAP041_BOSS_S180_2PASSES, garde ce profil avec deux tours de fraise au lieu de trois. L’édition FIKA d’UndA affiche le couple reconnu à côté de la révision et vérifie les empreintes et le profil. Les kits R4 reconnus conservent 0,08 à 0,14 mm. Chaque face demande son propre relevé. Les kits compacts gardent le statut essai avec contrôle opérateur. Le lot 012_CAP024 (0,12 mm nominal, plafond 0,24 mm avec compensation d’enfoncement bornée) est la révision courante pour l’essai à 0,12 mm nominal ; le lot 012_CAP018 reste reconnu et conservé.
