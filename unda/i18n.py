"""Operator messages. Preserve technical identifiers and kit labels."""
from .preferences import language

EN={
'Réglages':'Settings','Guide':'Guide','Fermer':'Close','Annuler':'Cancel',
'Enregistrer':'Save','Confirmer':'Confirm','Ouvrir':'Open','Face':'Side',
'Système':'System','Clair':'Light','Sombre':'Dark','Apparence':'Appearance',
'Langue':'Language','Port série':'Serial port','Détection automatique':'Auto detect',
'Autoriser ce port':'Allow this port','Actualiser':'Refresh',
'Proposer de corriger les permissions avant le lancement':'Offer to fix permissions before launch',
'Délai de chargement (s)':'Load timeout (s)','Sessions affichées':'Recent sessions',
'Lanceur UGS':'UGS launcher','Automatique':'Automatic','Parcourir':'Browse',
'Réinitialiser':'Reset','Choisir bin/ugsplatform':'Choose bin/ugsplatform',
'Aucun adaptateur USB série détecté':'No USB serial adapter detected',
'Plusieurs ports · choisir dans Réglages':'Multiple ports · select one in Settings',
'Port occupé · vérifier UGS':'Port busy · check UGS',
'Permission refusée':'Permission denied','Accès disponible':'Access available',
'Périphérique non reconnu':'Unrecognized device','Occupation inconnue':'Availability unknown',
'Vérification du port…':'Checking port…',
'Autorisation Linux en cours…':'Waiting for Linux authorization…',
'Le port a changé. Actualiser.':'Port changed. Refresh.',
'Accès non accordé. Relancer UndA depuis le menu du bureau ou utiliser le guide.':'Access not granted. Start UndA from the desktop menu or see the guide.',
'Autoriser ce compte à utiliser {} pour ce branchement ? Linux demandera une authentification.':'Allow this account to use {} until disconnected? Linux will request authentication.',
'Ouvrir hors connexion, sans palpage ?':'Open offline without probing?',
'UndA ne connecte pas la machine. Vérifier le port dans UGS.':'UndA does not connect the machine. Check the port in UGS.',
'UndA est déjà ouvert.':'UndA is already running.',
'01   /   IMPORT LOCAL':'01   /   LOCAL IMPORT','Préparer UGS':'Prepare UGS',
'Déposer un ZIP ici ou cliquer pour ouvrir':'Drop a ZIP here or click to open',
'Kits FIKA V2 et V3 R4 ou format UndA v1. Les données restent sur ce poste.':'FIKA V2 and V3 R4 kits or UndA v1 format. Data stays on this computer.',
'Interrompre le suivi':'Stop monitoring','Ouvrir les résultats':'Open results',
'Palpage et usinage manuels dans UGS. Avant un fichier déjà corrigé, effacer la carte de hauteur et désactiver Apply.':'Probe and machine manually in UGS. Before using a corrected file, clear the height map and turn Apply off.',
'Tâche en cours. Terminer le suivi avant de quitter. UndA ne commande pas la machine.':'Task in progress. Finish monitoring before quitting. UndA does not control the machine.',
'Interrompre cette tâche ? Arrêter le suivi ne stoppe pas la machine. Un calcul déjà amorcé se termine.':'Stop this task? Stopping monitoring does not stop the machine. An ongoing calculation will finish.',
'Annuler l’import':'Cancel import','Action refusée · ':'Action refused · ',
'Choisir une seule archive locale, hors tâche active.':'Choose one local archive while idle.',
'Ouvrir le kit ZIP':'Open ZIP kit','Archives ZIP':'ZIP archives','Changer de kit':'Change kit',
'Import et vérification…':'Importing and verifying…','mesures':'measurements','Pas':'Step','à':'to',
'Préparer la face {} et ouvrir UGS':'Prepare side {} and open UGS',
'Vérifier la carte et la face. UGS doit être fermé.':'Check the board and side. Close UGS first.',
'Aperçu uniquement · empreinte de confiance manquante.':'Preview only · trusted fingerprint required.',
'Confirmer la fin de la face A, le retournement et le nouveau repère.':'Confirm side A is finished, the board is flipped and the new origin is verified.',
'Confirmer la carte et le repère de la face A.':'Confirm the board and the origin for side A.',
'Capture seule, sans correction.':'Capture only, no correction.',
'Face vierge, sonde sur outil. UGS fermé. Un relevé neuf sera nécessaire.':'Uncut side, tool probe. UGS closed. A new scan is required.',
' · Retour enregistré localement.':' · Return saved locally.',
'Ouvrir la session':'Open session','Préparation du profil et du journal…':'Preparing profile and log…',
'Sessions locales':'Local sessions','Retours ZIP':'Return ZIPs','Dossier':'Folder',
'Nouvel essai':'New attempt','Réexporter':'Export again','Aucune session enregistrée.':'No sessions yet.',
'Retour vérifié · ':'Verified return · ','Export local…':'Local export…',
'Capture validée · aucune correction générique':'Capture verified · no automatic correction',
'Audits cuivre et contour réussis · contrôle opérateur requis':'Copper and outline checks passed · operator review required',
'Audit cuivre réussi · contrôle opérateur requis':'Copper check passed · operator review required',
'Préparation en cours':'Preparing','Interrompue':'Interrupted',
'Fichier confirmé par UGS · vérifier le repère et palper dans UGS':'File confirmed by UGS · check the origin and probe in UGS',
'Palpage · ':'Probing · ','Vérification et calcul en cours…':'Verifying and calculating…',
'Vérification du retour local…':'Verifying local return…',
'Accès série refusé. Vérifier le port dans les réglages.':'Serial access denied. Check the port in Settings.',
'Fermer UGS et vérifier son verrou avant la préparation.':'Close UGS and check its lock before preparing.',
'Suivi interrompu. La machine reste sous le contrôle d’UGS.':'Monitoring stopped. The machine remains under UGS control.',
'UGS fermé avant le relevé complet.':'UGS closed before the scan was complete.',
'Le fichier actif a changé. Relevé refusé.':'Active file changed. Scan rejected.',
'UGS Linux 2.1.27 non reconnu. Vérifier la version et UNDA_UGS.':'UGS Linux 2.1.27 not recognized. Check version and UNDA_UGS.',
'Ouvrir puis fermer UGS une fois pour créer son profil et son journal.':'Open and close UGS once to create its profile and log.',
'Import annulé':'Import cancelled','Espace disque insuffisant':'Insufficient disk space',
'Kit non reconnu. Utiliser un R4 vérifié ou un kit unda.v1.':'Unknown kit. Use a verified R4 or unda.v1 kit.',
'Mode capture':'Capture mode','Correction FIKA':'FIKA correction',
'Réglages invalides, valeurs par défaut utilisées.':'Invalid settings, using defaults.',
'Enregistrement impossible':'Cannot save settings','Réglages enregistrés':'Settings saved',
'Accès au port':'Port access','Connexion':'Connection','Interface':'Interface',
'Fichier ZIP invalide':'Invalid ZIP file','Vérifier le lanceur UGS':'Check the UGS launcher',
}

def tr(text):
    if language()=='fr':
        return text
    if text in EN:
        return EN[text]
    for prefix in ('Palpage · ','Cuivre refusé · ','Fichier modifié : ',
                   ' · carte de référence prudente, '):
        if text.startswith(prefix):
            tail=text[len(prefix):]
            if prefix==' · carte de référence prudente, ':
                tail=tail.replace(' point(s) bas isolé(s) corrigé(s), carte brute conservée',
                                  ' isolated low point(s) corrected, raw map preserved')
            return EN[prefix]+tail
    return text

EN.update({
'Sonde sur outil uniquement. Vérifier l’épaisseur dans UGS.':'Tool probe only. Check thickness in UGS.',
'Schéma AutoLevel UGS incompatible':'Incompatible UGS AutoLevel schema',
'Nombre de mesures incorrect':'Incorrect measurement count',
'Nœud manquant ou doublon':'Missing or duplicate node',
'Sortie cuivre incomplète':'Incomplete copper output',
'Lanceur UGS introuvable':'UGS launcher not found',
'Mesure hors limites':'Measurement out of bounds',
'Cuivre refusé · ':'Copper rejected · ',
'Cuivre validé · contour refusé':'Copper verified · outline rejected',
'Configuration modifiée en parallèle':'Configuration changed concurrently',
'Nœud hors grille':'Node outside the grid','audit absent':'missing audit',
'Ligne de journal trop longue':'Log line too long','Face non confirmée par UGS':'Board side not confirmed by UGS',
'Annulé ou configuration modifiée':'Cancelled or configuration changed',
'Mesure illisible':'Unreadable sample','Trop de points':'Too many measurements',
'Chargement non confirmé par UGS':'File load not confirmed by UGS',
'Journal UGS perdu':'Lost UGS log','Rotation pendant le relevé. Recommencer.':'Log rotated during scan. Start again.',
'Document trop volumineux':'Document too large','Échec de relecture':'Read-back failed',
'Chemin ZIP interdit':'Unsafe ZIP path','Pas de grille invalide':'Invalid grid spacing',
'Grille hors limites':'Grid outside limits','Format non pris en charge':'Unsupported format',
'Kit vide':'Empty kit','Archive absente ou supérieure à 128 Mio':'Missing archive or larger than 128 MiB',
'Copie locale altérée':'Damaged local copy','Kit générique en aperçu. Empreinte de confiance requise.':'Generic kit preview. Trusted digest required.',
'Archive modifiée':'Archive changed','Signature invalide':'Invalid signature',
'Signature d’export invalide':'Invalid export signature',
'Kit illisible ou mal formé.':'Unreadable or malformed kit.','Archive ZIP illisible':'Unreadable ZIP archive',
'Course ou vitesse de sonde excessive':'Excessive probe travel or speed',
'Moteur local à reconstruire':'Rebuild the local engine',
'Taille ou nombre de fichiers hors limite':'File count or size exceeds limit',
'Version inconnue':'Unknown version','Carte invalide':'Invalid board','Nom ZIP ambigu':'Ambiguous ZIP entry',
'Lien, chiffrement ou type interdit':'Link, encryption or unsupported file type',
'Fichier incomplet':'Incomplete file','Parcours invalide':'Invalid toolpath',
'Grille ou repère invalide':'Invalid grid or origin','Réglages de sonde incompatibles':'Incompatible probe settings',
'Repère invalide':'Invalid origin','ZIP modifié pendant la copie':'ZIP changed during copy',
'Profil incompatible':'Incompatible profile','Décompression excessive':'Decompression limit exceeded',
'Fichier modifié : ':'File changed: ','Retour illisible':'Unreadable return',
'Lien refusé':'Link refused','Retour supérieur à 128 Mio':'Return exceeds 128 MiB',
'Échec de vérification du retour':'Return verification failed','Journal déjà surveillé.':'Log already monitored.',
'Préférences et journal présents':'Preferences and log available',
})

EN.update({
    'Étapes':'Workflow','Étapes invalides':'Invalid steps','En charge':'Charging',
    'Décharge':'Discharging','Chargée':'Full','Charge inactive':'Not charging',
    'État inconnu':'Unknown state','Batterie indisponible':'Battery unavailable',
    'Secteur':'AC connected','Hors secteur':'AC disconnected','Secteur indéterminé':'AC status unknown',
    'Batterie faible · Aucun arrêt machine. Vérifier UGS immédiatement.':
        'Low battery · Machine NOT stopped. Check UGS immediately.',
    'Repère enregistré':'Bookmark saved','Échec de sauvegarde':'Save failed',
    'Fermer':'Close','Enregistrer le repère':'Save bookmark',
    'Suivi manuel uniquement. Aucune commande machine ni reprise automatique.':
        'Manual tracking only. No machine control or automatic resume.',
    'Préparation bloquée · batterie faible':'Preparation blocked · low battery',
})

EN.update({
 'Pilotage inactif':'Controls off','Connexion à UGS…':'Connecting to UGS…',
 'UGS hors connexion':'UGS disconnected','En attente de coupe':'Waiting for a cut',
 'Coupe en cours':'Cutting','Arrêt des axes…':'Stopping axes…',
 'Arrêt de la broche…':'Stopping spindle…','Pause confirmée par GRBL':'GRBL confirmed hold',
 'Préparer les pauses programmées':'Prepare planned pauses','Choisir le cuivre corrigé':'Choose corrected copper',
 'Confirmer le dégagement physique des remontées Z du parcours et Apply désactivé dans UGS. Chaque point préparé impose un arrêt.':'Confirm physical clearance at Z retracts and Apply disabled in UGS. Every prepared checkpoint stops.',
 'Confirmer la fraise dégagée, le repère intact et la puissance machine disponible.':'Confirm tool clearance, unchanged work coordinates and machine power.',
 'Pause programmée · contrôler le dégagement':'Planned pause · verify clearance','Pause demandée · prochain point':'Pause requested · next checkpoint',
 'Pause · fraise non dégagée · reprise bloquée':'Paused · tool not retracted · resume blocked',
 'Reprise bloquée · dégagement Z non confirmé':'Resume blocked · Z clearance unconfirmed',
 'Demande en cours…':'Request pending…','Reprise en cours…':'Resuming…',
 'État non confirmé':'Unconfirmed state','Arrêt non garanti · vérifier UGS':'Stop unconfirmed · check UGS',
 'Liaison perdue · vérifier UGS':'Link lost · check UGS','Contrôleur incompatible':'Unsupported controller',
 'Contrôle indisponible':'Controls unavailable','Reprise refusée · vérifier UGS':'Resume denied · check UGS',
 'Relancer la broche et les axes ? Vérifier la zone libre, le même outil et le repère inchangé.':
 'Restart spindle and axes? Confirm clearance, same tool and unchanged origin.',
 'Activer Pause et Play pour cette session UGS ? GRBL 1.1 et broche horaire pilotée requis. Sous 60 % hors secteur, pause automatique. Annuler conserve le suivi seul.':
 'Enable Pause and Play for this UGS session? Requires GRBL 1.1 and a controlled clockwise spindle. Auto-pause below 60% off AC. Cancel for monitoring only.',
 'Batterie faible · Vérifier immédiatement les axes et la broche dans UGS.':'Low battery · Check axes and spindle in UGS immediately.',
 'Tâche en cours. Terminer le suivi avant de quitter.':'Finish monitoring before closing.',
 'Quitter coupe la surveillance et les commandes UndA. UGS reste actif. Continuer ?':
 'Closing stops monitoring and UndA controls. UGS remains active. Continue?',
})

EN['Échec de sauvegarde · vérifier UGS']='Save failed · check UGS'

EN.update({
'Annuler':'Cancel','Préparer la face {}':'Prepare side {}','Ouvrir UGS':'Open UGS',
'Session UGS interrompue':'UGS session interrupted','Préparation bloquée':'Cannot prepare UGS',
'Préparation annulée':'Preparation cancelled',
'Activer Pause et Play pour cette session':'Enable Pause and Play for this session',
'GRBL 1.1 et broche horaire pilotée requis. Pause automatique sous 60 % hors secteur. Laisser décoché pour le suivi seul.':'Requires GRBL 1.1 and a controlled clockwise spindle. Auto-pause below 60% off AC. Leave unchecked for monitoring only.',
'UndA va appliquer le profil et ouvrir le fichier dans UGS. Aucun palpage ni usinage ne démarre ici.':'UndA will apply the profile and open the file in UGS. This does not start probing or cutting.',
'UGS est déjà ouvert. Attendre la fin de toute opération, fermer UGS normalement puis réessayer. UndA doit charger le profil avant de démarrer UGS.':'UGS is already open. Wait until all operations are complete, close UGS normally and try again. UndA needs to load the profile before starting UGS.',
'Verrou UGS détecté dans ~/.ugsplatform/lock. Attendre la fermeture complète. Si le verrou persiste, vérifier les autres sessions. Ne pas supprimer le verrou.':'UGS lock detected at ~/.ugsplatform/lock. Wait until UGS closes completely. If the lock remains, check other sessions. Do not delete the lock.',
})
EN.update({
'Mémoire insuffisante pour UGS. Fermer les applications inutilisées puis réessayer.':'Insufficient memory for UGS. Close unused applications and try again.',
'Module Pause/Play non chargé. Réessayer sans cocher le pilotage.':'Pause/Play module failed to load. Retry with controls unchecked.',
'Exécution refusée. Vérifier les permissions du lanceur UGS et de Java.':'Execution denied. Check UGS launcher and Java permissions.',
'Affichage Java indisponible. Lancer UGS depuis la session graphique.':'Java display unavailable. Start UGS from the graphical desktop.',
'Échec Java. Vérifier la distribution Linux complète UGS 2.1.27.':'Java failed. Check the full UGS 2.1.27 Linux distribution.',
'UGS arrêté avant le chargement. Tester le lanceur seul hors machine puis vérifier le journal UGS.':'UGS exited before loading. Test its launcher separately with the machine disconnected and check the UGS log.',
})
EN['Profil AutoLevel incomplet. Ouvrir le module de palpage dans UGS 2.1.27 hors machine puis fermer UGS.']='Incomplete AutoLevel profile. Open the probe module in UGS 2.1.27 with the machine disconnected, then close UGS.'
EN.update({
'Verrou UGS résiduel archivé.':'Leftover UGS lock archived.',
'Le verrou UGS a changé pendant la vérification. Réessayer.':'The UGS lock changed during verification. Try again.',
'Un processus Java ou UGS est actif. Fermer UGS normalement puis réessayer.':'A Java or UGS process is active. Close UGS normally and try again.',
'Installation UndA incomplète ou mélangée. Réinstaller depuis un ZIP complet puis relancer UndA.':'Incomplete or mixed UndA installation. Reinstall from a complete ZIP and start UndA again.',
'Installation UndA':'UndA installation',
'Ouverture du dossier refusée':'Could not open the folder',
})

EN['Suivi actif · ouvrir le fichier cuivre RAW de la face avant le palpage.']='Monitoring · open the RAW copper file for this side before probing.'
EN.update({
'Fin de gravure · archiver':'Finish cut and archive',
'Choisir le dossier carte du workflow FIKA':'Choose the FIKA workflow board folder',
'Session seule':'Session only','Utiliser ce dossier':'Use this folder',
'Confirmer que la gravure est terminée et archiver la correction de cette session ?':'Confirm machining has finished and archive this session’s correction?',
'Correction archivée.':'Correction archived.',
'Choisir le dossier de la carte FIKA sélectionnée.':'Choose the selected FIKA board folder.',
'Dossier de face invalide.':'Invalid board side folder.',
'Le parcours ou le profil du workflow FIKA diffère du kit.':'The FIKA workflow toolpath or profile differs from the kit.',
'La correction courante a changé. Archivage annulé.':'The current correction changed. Archiving cancelled.',
'Emplacement d’archivage invalide.':'Invalid archive location.',
})

EN.update({
 'Surveillance UGS active':'UGS monitoring active',
 'Fin UGS confirmée · correction archivée.':'UGS completion confirmed · correction archived.',
 'Fin UGS détectée · archivage refusé, vérifier la correction courante.':'UGS completion detected · archive refused, check the current correction.',
})
EN.update({
'Points suspects · vérifier et refaire le palpage sur la même face.':'Suspect points · inspect and probe the same side again.',
'Premier relevé propre · refaire pour confirmer.':'First clean scan · probe again to confirm.',
'Relevés différents · refaire pour confirmer.':'Scans differ · probe again to confirm.',
})
EN.update({
'Palpage local enregistré · 20 points · voir le retour ZIP.':'Local probe recorded · 20 points · see the return ZIP.',
'Face A reconnue · grille complète ou relevé local X96 à 102 / Y−52 à −44.':'Side A recognized · full grid or local probe X96 to 102 / Y−52 to −44.',
'Palpage local · hauteur hors limites.':'Local probe · height out of bounds.',
'Palpage local · nœud invalide ou doublon.':'Local probe · invalid or duplicate node.',
'Palpage local · grille incomplète.':'Local probe · incomplete grid.',
})

EN['Kits FIKA V2 et V3 R4 ou compacts 0,10–0,18 / 0,12–0,18 / 0,12–0,24 / 0,15–0,33 / 0,15–0,41 / 0,18–0,33, S180/S200, et format UndA v1.']='FIKA V2 and V3 R4 or compact 0.10–0.18 / 0.12–0.18 / 0.12–0.24 / 0.15–0.33 / 0.15–0.41 / 0.18–0.33, S180/S200 kits, and UndA v1 format.'

EN[' · Aucun G-code généré : relevé refusé.']=' · No G-code generated: scan refused.'
EN[' · Aucun G-code généré : relevé refusé par le contrôle qualité.']=' · No G-code generated: scan refused by quality control.'
EN[' · carte de référence prudente, ']=' · conservative reference map, '
EN.update({
})

EN[' · carte de référence prudente, ']=' · conservative reference map, '
EN.update({
'Aucun G-code généré : relevé refusé par le contrôle qualité.':'No G-code generated: scan refused by quality control.',
})
EN['RAW ouvert non reconnu par le kit importé · vérifier le dossier carte et la révision du kit.']='RAW not recognized by the imported kit · check the board folder and kit revision.'

EN.update({
'Palpage et gravure, pas à pas':'Probing and milling, step by step','Plus':'More','Sessions':'Sessions',
'Préparer les pauses à 10 mm':'Prepare 10 mm pauses','Pauses à 10 mm':'10 mm pauses',
'Créer une copie du cuivre corrigé avec des arrêts : fraise levée à Z10, broche arrêtée. À chaque arrêt, la gravure attend votre Play. Vérifier que Z10 est libre sur la machine et Apply désactivé dans UGS.':'Create a copy of the corrected copper file with stops: tool raised to Z10, spindle off. At every stop the job waits for your Play. Check that Z10 is clear on the machine and Apply is off in UGS.',
'{} arrêts à Z10 préparés. Ouvrir ce fichier dans UGS : {}':'{} stops at Z10 prepared. Open this file in UGS: {}',
'Dans UGS : 1 effacer la carte de hauteur · 2 décocher Apply · 3 ouvrir {}':'In UGS: 1 clear the height map · 2 turn Apply off · 3 open {}',
'Hauteur corrigée deux fois : le fichier est déjà corrigé et Apply est coché dans UGS. Arrêter la gravure, décocher Apply, puis rouvrir le fichier.':'Height corrected twice: the file is already corrected and Apply is on in UGS. Stop the job, turn Apply off, then reopen the file.',
'Fichier brut envoyé sans correction de hauteur. Arrêter la gravure et ouvrir le fichier corrigé par UndA.':'Raw file sent without height correction. Stop the job and open the file corrected by UndA.',
'Correction de hauteur en ordre dans UGS.':'Height correction is in order in UGS.',
'Diagnostic':'Diagnostics',
'Diagnostic en cours sur ce PC.':'Collecting diagnostics on this computer.',
'Clé pleine, retirée ou protégée. Diagnostic gardé sur ce PC.':'Stick full, removed or read-only. Diagnostics kept on this computer.',
'Comment est la gravure ? (facultatif)':'How is the engraving? (optional)',
'Précision : endroit, fraise changée…':'Detail: where, bit changed…',
'Clé {} · {:.1f} Go libres':'Stick {} · {:.1f} GB free',
'Aucune clé USB détectée. Branchez-en une : elle apparaîtra ici.':'No USB stick found. Plug one in and it will appear here.',
'Sur ce PC, dans Documents':'On this computer, in Documents',
'Clé {} détectée. Enregistrer le diagnostic dessus ou sur ce PC ?':'Stick {} found. Save diagnostics on it or on this computer?',
'Choisir…':'Choose…',
'Plus tard':'Later',
'Non précisé':'Not specified',
'Bon partout':'Good everywhere',
'Trop légère loin des brides':'Too shallow away from the clamps',
'Trop légère partout':'Too shallow everywhere',
'Trop profonde':'Too deep',
'Devenue légère d’un coup':'Suddenly became shallow',
'Fraise cassée ou changée':'Bit broken or changed',
'Où enregistrer le diagnostic ?':'Where should the diagnostics be saved?','Sur ce PC':'On this computer',
'Coupe en cours. Lancer le diagnostic pendant une pause ou à la fin.':'Cutting. Run diagnostics during a pause or at the end.',
'Aucune clé USB détectée. Brancher une clé puis recommencer, ou enregistrer sur ce PC.':'No USB stick found. Plug one in and retry, or save on this computer.',
'Diagnostic en cours. Ne pas retirer la clé.':'Diagnostics running. Do not remove the stick.','Diagnostic impossible · ':'Diagnostics failed · ',
'Diagnostic enregistré et vérifié sur {}. Éjecter la clé avant de la retirer.':'Diagnostics saved and verified on {}. Eject the stick before removing it.',
'Diagnostic enregistré sur ce PC.':'Diagnostics saved on this computer.',
'Reprendre':'Resume',
'1 · Kit':'1 · Kit','2 · Carte et face':'2 · Board and side','3 · Palper dans UGS':'3 · Probe in UGS',
'Carte de palpage':'Probe map','Aucun kit ouvert':'No kit open',
'Chaque point mesuré s’affichera ici pendant le palpage.':'Each measured point will appear here while probing.',
'Commencer par ouvrir un kit ZIP. Les kits FIKA V2 et V3 vérifiés et le format UndA v1 sont reconnus.':'Start by opening a ZIP kit. Verified FIKA V2 and V3 kits and the UndA v1 format are recognized.',
'Surveillance au prochain lancement':'Monitoring at next launch',
'à mesurer':'to measure','mesuré':'measured','à vérifier':'to check',
'UGS s’ouvrira hors connexion : palpage impossible pour le moment.':'UGS will open offline: probing is not possible for now.',
'Surveillance avec Pause et Play':'Monitoring with Pause and Play',
'GRBL 1.1 et broche horaire pilotée requis. Pause automatique sous 60 % hors secteur. Désactiver pour le suivi du palpage seul.':'Requires GRBL 1.1 and a controlled clockwise spindle. Auto-pause below 60% off AC. Turn off for probe monitoring only.',
'Interface':'Interface','Palpage':'Probing','Connexion':'Connection','Version':'Version',
'Aperçu immédiat. Annuler rétablit le thème précédent.':'Instant preview. Cancel restores the previous theme.',
'Langue du système détectée :':'Detected system language:',
'Longueur de la liste Sessions. Aucune mesure n’est supprimée.':'Length of the Sessions list. No measurement is deleted.',
'Activée au départ de chaque ouverture d’UGS. Elle reste désactivable dans la fenêtre de confirmation. Pause automatique sous 60 % hors secteur.':'On by default each time UGS opens. You can still turn it off in the confirmation window. Auto-pause below 60% off AC.',
'Attente maximale pour qu’UGS confirme le fichier. Augmenter sur un PC lent.':'Longest wait for UGS to confirm the file. Increase on a slow computer.',
'Proposer l’autorisation du port':'Offer port permission',
'Demande avant l’ouverture d’UGS si Linux refuse l’accès au port.':'Asks before opening UGS when Linux denies access to the port.',
'Laisser vide pour la détection automatique d’UGS 2.1.27.':'Leave empty to detect UGS 2.1.27 automatically.',
'Action refusée':'Action refused',
'Aucun point de pause compatible dans ce parcours':'No compatible pause point in this toolpath',
'Audit cuivre ou empreinte invalide':'Invalid copper audit or fingerprint',
'Bloc G-code incompatible avec les pauses':'G-code block incompatible with pauses',
'Bloc G-code non pris en charge':'Unsupported G-code block',
'Choisir le fichier cuivre corrigé CONTROLE_OPERATEUR.gcode':'Choose the corrected copper file CONTROLE_OPERATEUR.gcode',
'Coordonnée invalide':'Invalid coordinate','Intervalle invalide':'Invalid interval',
'Mode incompatible avec les pauses':'Mode incompatible with pauses',
'Repère ou mouvement incompatible':'Incompatible frame or motion',
'Un autre fichier de pauses existe déjà':'Another pause file already exists',
'Bornes du profil 0,15–0,33 S180 invalides':'Invalid 0.15–0.33 S180 profile limits',
'Bornes du profil 0,15–0,33 invalides':'Invalid 0.15–0.33 profile limits',
'Bornes du profil 0,15–0,41 bosses S180 invalides':'Invalid 0.15–0.41 bump S180 profile limits',
'Bornes du profil 0,18–0,33 invalides':'Invalid 0.18–0.33 profile limits',
'Consigne broche du kit S180 invalide':'Invalid spindle command in the S180 kit',
'Consigne broche du kit S200 invalide':'Invalid spindle command in the S200 kit',
'Paramètres du profil 0,15/0,18–0,33 invalides':'Invalid 0.15/0.18–0.33 profile parameters',
'Paramètres du profil bosses renforcées invalides':'Invalid reinforced bump profile parameters',
'Profil adaptatif du kit compact invalide':'Invalid adaptive profile in the compact kit',
'Profondeur du kit compact invalide':'Invalid depth in the compact kit',
})
