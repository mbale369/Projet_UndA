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
- Lancer ./UndA ou ./UndA --doctor. Tests avec /usr/bin/python3 -B -m unittest discover -s tests.

## UndA 1.1

Le mode autonome et les tests unitaires doivent fonctionner sans engine/.
Les paquets publics excluent ce moteur. Les préférences sont dans unda/preferences.py,
les traductions dans unda/i18n.py et le diagnostic dans unda/ports.py.
Aucune ouverture de port. Correction limitée au périphérique identifié après
confirmation et authentification Linux, sans élargir les droits du groupe.
Ne pas relancer le test UGS réel si un adaptateur est branché.
- archives/ conserve les anciens paquets et leurs inventaires hors Git. docs/INSTALLATION.md accompagne le ZIP Lubuntu.

## Pilotage facultatif 1.3

Seule exception à la règle de lecture seule pour l’application, sur demande explicite de Kiunda et activation par session, la pause et la reprise du même envoi via UGS. Aucun accès direct au port, aucune coupe lancée par UndA. Ne jamais activer le pilotage sur matériel réel pendant les tests. Sources dans unda/control.py et unda/UndaLink.java, extension locale unda/unda-link.jar reconstruite avec tests/build_link.sh. Les tests de décodage tests/LinkTest.java utilisent des états synthétiques.
