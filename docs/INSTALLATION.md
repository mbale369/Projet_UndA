# UndA 1.2.1 sur Lubuntu

Copier le ZIP sur le PC. Les commandes ci-dessous supposent un terminal ouvert dans son dossier. Utiliser le compte habituel. Débrancher la machine pour toute l’installation et les essais. Fermer UndA et Universal Gcode Sender (UGS), le logiciel qui pilote la machine.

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
sha256sum UndA-1.2.1-Lubuntu-FIKA.zip
```

Dans le même terminal, sans réutiliser un ancien dossier, lancer les commandes suivantes. Pour la version publique, retirer `-FIKA` du nom et de la variable. Elle ne contient pas le moteur FIKA.

```sh
nom=UndA-1.2.1-Lubuntu-FIKA
dossier=$(mktemp -d "$HOME/UndA-install.XXXXXX") &&
unzip -q "$nom.zip" -d "$dossier" &&
cd "$dossier/$nom" &&
sha256sum -c --quiet SHA256SUMS && echo "Intégrité vérifiée"
```

Continuer uniquement après le message de réussite.

## 3. Préparer UGS si nécessaire

Si UGS 2.1.27 est déjà reconnu, conserver son installation. Sinon, pour le paquet privé avec archive UGS, installer dans un emplacement libre. Conserver toute installation existante. La [version officielle 2.1.27](https://github.com/winder/Universal-G-Code-Sender/releases/tag/v2.1.27) est aussi disponible séparément.

```sh
dest="$HOME/Applications/UGS"
test -f ugs-2.1.27-linux-x64.tar.gz &&
mkdir -p "$dest" &&
test ! -e "$dest/ugsplatform-linux-x64" &&
tar -xzf ugs-2.1.27-linux-x64.tar.gz -C "$dest" &&
"$dest/ugsplatform-linux-x64/bin/ugsplatform"
```

Ouvrir puis fermer UGS une fois hors machine afin de créer le profil et le journal. Si UGS est installé ailleurs, choisir son fichier `bin/ugsplatform` dans les réglages d’UndA.

## 4. Installer UndA

Choisir une seule commande, toujours depuis le dossier extrait. Pour une première installation, exécuter

```sh
sh install.sh
```

Pour mettre à jour une installation standard 1.0.0, 1.1.0, 1.1.1, 1.1.2 ou 1.2.0, exécuter

```sh
sh install.sh --upgrade
```

Si le programme refuse une installation personnalisée, conserver les fichiers en place. Ne pas forcer. Vérifier puis ouvrir depuis le menu UndA ou le terminal.

```sh
"$HOME/.local/bin/unda" --doctor
"$HOME/.local/bin/unda"
```

Vérifier la version 1.2.1, le chemin UGS et la présence du profil et du journal. Un port absent est attendu pendant le test hors machine. Les données restent dans `~/.local/share/unda`. Les kits des circuits sont séparés du logiciel.

## 5. Vérifier les fonctions disponibles

- Avec un ZIP FIKA V2 ou V3 R4 reconnu et le moteur présent, vérifier « Correction FIKA » et la grille. L’opérateur lance le palpage dans UGS. UndA contrôle le relevé, applique la correction adaptative et vérifie le cuivre, puis le contour sur B. Tout refus impose de contrôler les résultats. Lire le guide avant utilisation.
- Le format générique unda.v1 signé permet la capture contrôlée. Il ne produit pas de correction adaptative. « Étapes » conserve un repère manuel par kit, carte et face. Il ne valide aucune opération physique.
- Garder UndA ouvert. Toutes les cinq secondes, même fenêtre réduite, il consulte la batterie du PC. Après au moins cinq secondes de décharge confirmée hors secteur sous 60 %, il signale le risque, sauvegarde la sélection disponible et bloque une nouvelle préparation. Un secteur détecté ou indéterminé inhibe ces actions. À 60 % exactement, aucune alerte. Vérifier la présence du pourcentage et le changement d’état du chargeur hors machine. Si la batterie est indisponible, aucune détection fiable n’est possible.
- **Aucun arrêt automatique des axes ou de la broche.** Une alerte ou un repère ne suspend pas UGS. Le repère ne permet aucune reprise exacte. Ne jamais rejouer 00 pour reprendre une coupe. Le PC ne surveille pas l’alimentation de la machine.
