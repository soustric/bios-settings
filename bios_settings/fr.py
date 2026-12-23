"""French translations of the messages, keyed by the English text (see i18n.py).

A test checks that every message of the code is here, with the same placeholders, and that
nothing here is left over. To translate a new message, add its English text and its French
translation; keep the placeholders ({name}) and their format ({n:.1f}) as they are.
"""
MESSAGES = {
    # --- cbs.py ---------------------------------------------------------------
    'unexpected structure identifier': 'identifiant de structure inattendu',
    'unexpected useful size': 'taille utile inattendue',
    '{n} bytes instead of {size}': '{n} octets au lieu de {size}',
    '{n} bytes: too short': '{n} octets : trop court',

    # --- cli.py -----------------------------------------------------------------
    'Takes effect at the next boot.': 'Prend effet au prochain démarrage.',
    'The BIOS copies this setting into the APCB: it has no effect until "apcb-checksum --update --apply".':
        'Le BIOS recopie ce réglage dans l\'APCB : il reste sans effet jusqu\'à '
        '« apcb-checksum --update --apply ».',
    'unknown: catalog built before they were recorded, build it again with the catalog command':
        'inconnus : catalogue antérieur à leur relevé, refaites-le avec la commande catalog',
    'none': 'aucun',
    'Restored and read back. Takes effect at the next boot.': 'Restauré et relu. Prend effet au prochain démarrage.',
    'Backup taken from a copy of the variables ({directory}), not from those of the machine: nothing is '
    'written.':
        'Sauvegarde prise sur une copie des variables ({directory}), pas sur celles de la machine : rien '
        'n\'est écrit.',
    'The stored checksum does not match the settings of the variable. What the APCB holds, the\n'
    'tool does not read: at boot, the BIOS only copies the variable when the stored checksum\n'
    'differs from the one of the APCB.':
        'La somme de contrôle enregistrée ne correspond pas aux réglages de la variable. Ce que contient l\'APCB,\n'
        'l\'outil ne le lit pas : au démarrage, le BIOS ne recopie la variable que si la somme de\n'
        'contrôle enregistrée diffère de celle de l\'APCB.',
    'the red list only applies to {version}; under the BIOS {bios!r}, no dangerous setting is flagged.':
        'la liste rouge ne vaut que pour {version} ; sous le BIOS {bios!r}, aucun réglage dangereux '
        'n\'est signalé.',
    'WARNING: no UEFI volume, this is probably not a BIOS.':
        'ATTENTION : aucun volume UEFI, ce n\'est probablement pas un BIOS.',
    'Nothing to change.': 'Rien à changer.',
    'BIOS flags unknown (catalog built before they were recorded): the tool does not know whether this '
    'setting is read-only or has a callback. Build the catalog again to know.':
        'Drapeaux du BIOS inconnus (catalogue antérieur à leur relevé) : l\'outil ne sait pas si ce '
        'réglage est en lecture seule ou à callback. Refaites le catalogue pour le savoir.',
    'Red list setting: nothing is written. Add --accept-risk to write it anyway.':
        'Réglage de la liste rouge : rien n\'est écrit. Ajoutez --accept-risk pour l\'écrire malgré tout.',
    'Backing up the variable failed: nothing is written.':
        'La sauvegarde de la variable a échoué : rien n\'est écrit.',
    'To go back: restore {folder} {variable} --apply': 'Pour revenir en arrière : restore {folder} {variable} --apply',
    'BIOS callback (CALLBACK): only this setting is written; in the BIOS screen, this choice would have run '
    'driver code, which may change other settings.':
        'Callback du BIOS (CALLBACK) : seul ce réglage est écrit ; dans l\'écran du BIOS, ce choix aurait '
        'exécuté du code du pilote, qui peut changer d\'autres réglages.',
    'Attributes or size different from the backup: nothing is written.':
        'Attributs ou taille différents de la sauvegarde : rien n\'est écrit.',
    'Dry run: nothing is written. Add --apply to restore.':
        'Simulation : rien n\'est écrit. Ajoutez --apply pour restaurer.',
    'Backing up the current state failed: nothing is written.':
        'La sauvegarde de l\'état actuel a échoué : rien n\'est écrit.',
    'The computation does not find its known values (defaults and test pattern): nothing is done.':
        'Le calcul ne retrouve pas ses valeurs connues (valeurs par défaut et motif de test) : rien n\'est '
        'fait.',
    'Up to date: the stored checksum matches the settings of the variable. This does not prove\n'
    'that the APCB holds them: at boot, the BIOS only copies the variable when this checksum\n'
    'differs from the one stored in the APCB, which the tool does not read.':
        'À jour : la somme de contrôle enregistrée correspond aux réglages de la variable. Cela ne prouve pas\n'
        'que l\'APCB les contienne : au démarrage, le BIOS ne recopie la variable que si cette\n'
        'somme diffère de celle enregistrée dans l\'APCB, que l\'outil ne lit pas.',
    'With --update, the computed checksum replaces the stored one; at the next boot, the BIOS\n'
    'will see the difference with the APCB and copy the variable into it, read at the boot after.':
        'Avec --update, la somme de contrôle calculée remplace l\'enregistrée ; au démarrage suivant, le BIOS\n'
        'verra l\'écart avec l\'APCB et y recopiera la variable, lue au démarrage d\'après.',
    ' and ': ' et ',
    'Fields never tried on the machine (only {tried} were): {never}. The security processor reads them from '
    'the APCB before the BIOS: a wrong setting can prevent booting, and restoring assumes that the machine '
    'boots. To copy them anyway, name them one by one: --accept {never}':
        'Champs jamais essayés sur la machine (seuls {tried} l\'ont été) : {never}. Le processeur de '
        'sécurité les lit dans l\'APCB avant le BIOS : un mauvais réglage peut empêcher le démarrage, et '
        'restaurer suppose que la machine démarre. Pour les recopier quand même, nommez-les un par un : '
        '--accept {never}',
    'Dry run: nothing is written. Add --apply to write.': 'Simulation : rien n\'est écrit. Ajoutez --apply pour écrire.',
    'Import refused: nothing is written, not even the other settings.':
        'Import refusé : rien n\'est écrit, pas même les autres réglages.',
    'BIOS flags unknown (catalog built before they were recorded): build the catalog again to see the '
    'read-only settings and those with a callback.':
        'Drapeaux du BIOS inconnus (catalogue antérieur à leur relevé) : refaites le catalogue pour voir les '
        'réglages en lecture seule ou à callback.',
    'Red list settings: nothing is written. Add --accept-risk to write them anyway.':
        'Réglages de la liste rouge : rien n\'est écrit. Ajoutez --accept-risk pour les écrire malgré tout.',
    'Takes effect at the next boot, except for the settings copied into the APCB: after '
    '"apcb-checksum --update --apply".':
        'Prend effet au prochain démarrage, sauf pour les réglages recopiés dans l\'APCB : après '
        '« apcb-checksum --update --apply ».',
    'WARNING: with the red list settings, the machine may no longer boot or be reachable, and restoring '
    'assumes both.':
        'ATTENTION : avec les réglages de la liste rouge, la machine peut ne plus démarrer ou ne plus être '
        'joignable, et restaurer suppose les deux.',
    'The interface needs a terminal: the input or the output is not one.':
        'L\'interface demande un terminal : l\'entrée ou la sortie n\'en est pas un.',
    "Read, back up and change the settings of the BIOS. Without a command: the keyboard interface, which "
    "reads the machine's chip or opens a file.":
        'Lire, sauvegarder et changer les réglages du BIOS. Sans commande : l\'interface au clavier, qui '
        'lit la puce de la machine ou ouvre un fichier.',
    'language of the messages (default: from the locale)': 'langue des messages (par défaut : celle du système)',
    'efivarfs folder (for tests)': 'dossier efivarfs (pour les essais)',
    'without a command: F10 may write to the BIOS, after confirmation':
        'sans commande : F10 peut écrire dans le BIOS, après confirmation',
    'folder of the backups, for the interface or for the command that follows':
        'dossier des sauvegardes, pour l\'interface ou pour la commande qui suit',
    '--backups given twice, with two folders': '--backups donné deux fois, avec deux dossiers',
    '--backups: the command {command} takes no backup': '--backups : la commande {command} ne fait pas de sauvegarde',
    'folder of the backups (default: $BIOS_SETTINGS_BACKUPS, else {default})':
        'dossier des sauvegardes (par défaut : $BIOS_SETTINGS_BACKUPS, sinon {default})',
    'copy the memory window of the chip (16 MiB below 4 GiB)': 'copier la fenêtre mémoire de la puce (16 Mio sous 4 Gio)',
    'number of reads compared': 'nombre de lectures comparées',
    'decode the menus of a BIOS image': 'décoder les menus d\'une image du BIOS',
    'search settings and read their current value': 'chercher des réglages et lire leur valeur actuelle',
    'options, help, menu, flags': 'options, aide, menu, drapeaux',
    'current value of a setting': 'valeur actuelle d\'un réglage',
    'back up the UEFI variables': 'sauvegarder les variables UEFI',
    'back up only the variables of this catalog': 'ne sauvegarder que les variables de ce catalogue',
    'change a setting (dry run without --apply)': 'changer un réglage (simulation sans --apply)',
    'also write a setting of the DS2501 red list': 'écrire aussi un réglage de la liste rouge de la DS2501',
    'write the settings by name to a readable file (JSON)':
        'écrire les réglages par leur nom dans un fichier lisible (JSON)',
    'a file, or - (default)': 'un fichier, ou - (par défaut)',
    'only the settings that differ from the default': 'seulement les réglages qui diffèrent du défaut',
    'apply an export again (dry run without --apply)': 'réappliquer un export (simulation sans --apply)',
    'an export, or - for the standard input': 'un export, ou - pour l\'entrée standard',
    'also write the settings of the DS2501 red list': 'écrire aussi les réglages de la liste rouge de la DS2501',
    'browse the menus with the keyboard (read-only without --write); without a file, the home screen of the '
    'interface':
        'parcourir les menus au clavier (lecture seule sans --write) ; sans fichier, l\'accueil de '
        'l\'interface',
    'a catalog (.json) or a BIOS image (.bin)': 'un catalogue (.json) ou une image du BIOS (.bin)',
    'F10 may write to the BIOS, after confirmation': 'F10 peut écrire dans le BIOS, après confirmation',
    'put a variable back from a backup (dry run without --apply)':
        'remettre une variable depuis une sauvegarde (simulation sans --apply)',
    'AMD CBS checksum of the DS2501: check it, or compute it again so that the BIOS copies the variable into '
    'the APCB (dry run without --apply)':
        'somme de contrôle AMD CBS de la DS2501 : la vérifier, ou la recalculer pour que le BIOS recopie la '
        'variable dans l\'APCB (simulation sans --apply)',
    'to name the settings': 'pour nommer les réglages',
    'replace the stored checksum with the computed one': 'remplacer la somme de contrôle enregistrée par la calculée',
    'also copy these fields, beyond those tried on the machine (0xc1, 0xc4)':
        'recopier aussi ces champs, hors de ceux essayés sur la machine (0xc1, 0xc4)',
    '  backup: {folder}': '  sauvegarde : {folder}',
    '{reads} identical reads, {n} bytes -> {path}': '{reads} lectures identiques, {n} octets -> {path}',
    'UEFI volumes: {volumes}, FF bytes: {ff:.0%}, AMD signature: {amd}':
        'volumes UEFI : {volumes}, octets FF : {ff:.0%}, signature AMD : {amd}',
    '{blocks} blocks (image and decompressed volumes), {formsets} form sets, {questions} questions -> {path}':
        '{blocks} blocs (image et volumes décompressés), {formsets} jeux de menus, {questions} questions '
        '-> {path}',
    'variables: {list}': 'variables : {list}',
    '{n} variables backed up to {folder}': '{n} variables sauvegardées dans {folder}',
    'Nothing is written.': 'Rien n\'est écrit.',
    '  variable {variable}-{guid}, attributes 0x{attributes:x}, {n} bytes':
        '  variable {variable}-{guid}, attributs 0x{attributes:x}, {n} octets',
    '  current {value:<22} bytes {bytes}': '  actuel  {value:<22} octets {bytes}',
    '  new     {value:<22} bytes {bytes}': '  nouveau {value:<22} octets {bytes}',
    'BIOS callback (CALLBACK): in the BIOS screen, this choice runs driver code, which may change other '
    'settings; the tool writes only this one.':
        'Callback du BIOS (CALLBACK) : dans l\'écran du BIOS, ce choix exécute du code du pilote, qui peut '
        'changer d\'autres réglages ; l\'outil n\'écrit que celui-ci.',
    'Dry run: nothing is written. Add --apply to write, and --accept-risk for this red list setting.':
        'Simulation : rien n\'est écrit. Ajoutez --apply pour écrire, et --accept-risk pour ce réglage de la '
        'liste rouge.',
    'Written and read back: {n} byte(s) changed.': 'Écrit et relu : {n} octet(s) modifié(s).',
    '--accept "{text}": expected offsets in hexadecimal, with 0x, separated by commas (0x4b,0x52).':
        '--accept « {text} » : décalages attendus en hexadécimal, avec 0x, séparés par des virgules '
        '(0x4b,0x52).',
    '{name}: stored checksum 0x{stored:08x}, computed on the variable 0x{computed:08x}':
        '{name} : somme de contrôle enregistrée 0x{stored:08x}, calculée sur la variable 0x{computed:08x}',
    '  bytes 8 to 11: {before} -> {after}': '  octets 8 à 11 : {before} -> {after}',
    'At the next boot, the BIOS copies the variable into the APCB (it writes the chip); the\n'
    'security processor reads it at the boot after. Check the real effect then: it does not\n'
    'apply everything (on the DS2501, it drops the forced UMA size).\n'
    'To go back before the next boot:\n'
    '  restore {folder} {name} --apply\n'
    'This backup only undoes the checksum, and only before that boot: it already holds the new\n'
    'settings. After a boot, to go back on the settings themselves, restore the backup taken by\n'
    'set or by F10 before changing them.':
        'Au prochain démarrage, le BIOS recopie la variable dans l\'APCB (il écrit la puce) ; le\n'
        'processeur de sécurité la lit au démarrage suivant. Vérifiez alors l\'effet réel : il\n'
        'n\'applique pas tout (sur la DS2501, il écarte la taille UMA imposée).\n'
        'Pour revenir en arrière avant le prochain démarrage :\n'
        '  restore {folder} {name} --apply\n'
        'Cette sauvegarde ne défait que la somme de contrôle, et seulement avant ce démarrage : elle contient\n'
        'déjà les nouveaux réglages. Après un démarrage, pour revenir sur les réglages eux-mêmes,\n'
        'restaurez la sauvegarde prise par set ou par F10 avant de les changer.',
    'Nothing is exported: the export would serve to write.': 'Rien n\'est exporté : l\'export servirait à écrire.',
    'Export of {date}: {n} settings, {unchanged} already at the right value, {changes} to change.':
        'Export du {date} : {n} réglages, {unchanged} déjà à la bonne valeur, {changes} à changer.',
    'Dry run: nothing is written. Add --apply to write, and --accept-risk for the red list settings.':
        'Simulation : rien n\'est écrit. Ajoutez --apply pour écrire, et --accept-risk pour les réglages de '
        'la liste rouge.',
    'To go back: restore {folder} VARIABLE --apply, for each of: {names}':
        'Pour revenir en arrière : restore {folder} VARIABLE --apply, pour chacune de : {names}',
    'Nothing is written: run again without --write to only read.':
        'Rien n\'est écrit : relancez sans --write pour seulement lire.',
    'WARNING: {problem}': 'ATTENTION : {problem}',
    '--write before the command only applies to the interface (browse, or no command)':
        '--write avant la commande ne vaut que pour l\'interface (browse, ou sans commande)',
    'No question "{question}". Look for it with: search CATALOG PATTERN':
        'Aucune question « {question} ». Cherchez-la avec : search CATALOGUE MOTIF',
    'WARNING: the backups are on a memory filesystem ({kind}): they will not survive a reboot. Set '
    'BIOS_SETTINGS_BACKUPS, or --backups, to a folder on a disk.':
        'ATTENTION : les sauvegardes sont sur un système de fichiers en mémoire ({kind}) : elles ne '
        'survivront pas à un redémarrage. Faites pointer BIOS_SETTINGS_BACKUPS, ou --backups, vers un dossier '
        'sur un disque.',
    '{path} already exists.': '{path} existe déjà.',
    'yes': 'oui',
    'no': 'non',
    '{n} setting(s) stored bit by bit, left out: the tool reads and writes whole bytes.':
        '{n} réglage(s) stocké(s) au bit près, laissé(s) de côté : l\'outil lit et écrit des octets entiers.',
    'WARNING: the image does not carry the version of the running BIOS ({version!r}): the catalog will only '
    'serve to read, not to write.':
        'ATTENTION : l\'image ne porte pas la version du BIOS en marche ({version!r}) : le catalogue ne '
        'servira qu\'à lire, pas à écrire.',
    'unreadable: {reason}': 'illisible : {reason}',
    '{id:<22} "{prompt}"  [{type}, {width} B]  current {current}':
        '{id:<22} « {prompt} »  [{type}, {width} o]  actuel {current}',
    '  unreadable: {name} ({error})': '  illisible : {name} ({error})',
    '"{prompt}": {reason}. Nothing is written.': '« {prompt} » : {reason}. Rien n\'est écrit.',
    '{path}: decoding failed ({error}). Nothing is written.':
        '{path} : échec du décodage ({error}). Rien n\'est écrit.',
    'RED LIST ({version}): {reason}': 'LISTE ROUGE ({version}) : {reason}',
    '  Possible way back: {recovery}': '  Retour possible : {recovery}',
    'WARNING: with this setting, the machine may no longer boot or be reachable, and restoring assumes both. '
    'Other way back: {recovery}':
        'ATTENTION : avec ce réglage, la machine peut ne plus démarrer ou ne plus être joignable, et '
        'restaurer suppose les deux. Autre retour : {recovery}',
    '{name}-{guid}: {n} byte(s) different from the backup': '{name}-{guid} : {n} octet(s) différent(s) de la sauvegarde',
    '{name} does not look like the expected structure ({reasons}). Nothing is done.':
        '{name} ne ressemble pas à la structure attendue ({reasons}). Rien n\'est fait.',
    'Settings copied into the APCB that differ from the default: {n}':
        'Réglages recopiés dans l\'APCB qui diffèrent du défaut : {n}',
    '(named by their offset only: --catalog to name them)':
        '(désignés par leur décalage seulement : --catalog pour les nommer)',
    '(accepted)': '(accepté)',
    '(never tried)': '(jamais essayé)',
    'WARNING: written, but reading back shows bytes changed outside the checksum: {offsets}\n'
    'To go back: restore {folder} {name} --apply':
        'ATTENTION : écrit, mais la relecture montre des octets modifiés hors de la somme de contrôle : {offsets}\n'
        'Pour revenir en arrière : restore {folder} {name} --apply',
    '{n} settings exported (those that differ from the default) -> {path}':
        '{n} réglages exportés (ceux qui diffèrent du défaut) -> {path}',
    '{n} settings exported -> {path}': '{n} réglages exportés -> {path}',
    '{n} variables invisible to the operating system (without the RT attribute), not exported: normal, only '
    'the BIOS reads them.':
        '{n} variables invisibles pour le système (sans l\'attribut RT), non exportées : normal, le BIOS seul '
        'les lit.',
    'Not exported: {name} ({reason})': 'Non exportée : {name} ({reason})',
    'Export made on another machine or under another BIOS than this catalog ({mismatches}): nothing is '
    'written.':
        'Export fait sur une autre machine ou sous un autre BIOS que ce catalogue ({mismatches}) : rien '
        'n\'est écrit.',
    '{n} setting(s) refused:': '{n} réglage(s) refusé(s) :',
    'RED LIST ({version}): "{prompt}": {reason}': 'LISTE ROUGE ({version}) : « {prompt} » : {reason}',
    'BIOS callbacks (CALLBACK): in the BIOS screen, changing these settings would run driver code, which may '
    'change others; the tool writes only these: {names}':
        'Callbacks du BIOS (CALLBACK) : dans l\'écran du BIOS, changer ces réglages exécuterait du code du '
        'pilote, qui peut en changer d\'autres ; l\'outil n\'écrit que ceux-ci : {names}',
    'Copied by the BIOS into the APCB, no effect until "apcb-checksum --update --apply": {names}':
        'Recopiés par le BIOS dans l\'APCB, sans effet jusqu\'à « apcb-checksum --update --apply » : {names}',
    'Written and read back: {name}, {n} byte(s) changed.': 'Écrit et relu : {name}, {n} octet(s) modifié(s).',
    'Without a terminal, no interface: give a command.': 'Sans terminal, pas d\'interface : donnez une commande.',
    '{path}: {error}. Nothing is written.': '{path} : {error}. Rien n\'est écrit.',
    '    menu: {formset} > {form}': '    menu : {formset} > {form}',
    '    flags: {flags}': '    drapeaux : {flags}',
    'Backup made on another machine or under another BIOS ({mismatches}): nothing is written.':
        'Sauvegarde faite sur une autre machine ou sous un autre BIOS ({mismatches}) : rien n\'est écrit.',
    'BIOS {version!r}: this computation only applies to {expected}. Nothing is done.':
        'BIOS {version!r} : ce calcul ne vaut que pour {expected}. Rien n\'est fait.',
    '  0x{offset:03x}{name}: default 0x{default:x}, current 0x{current:x}':
        '  0x{offset:03x}{name} : défaut 0x{default:x}, actuel 0x{current:x}',
    'Error while writing: {error}\nVariables written: {written}\nBackup taken before: {folder}':
        'Erreur en cours d\'écriture : {error}\nVariables écrites : {written}\nSauvegarde prise avant : {folder}',
    'Error: {error}': 'Erreur : {error}',
    'Several locations for "{question}"; give the identifier:':
        'Plusieurs emplacements pour « {question} » ; précisez l\'identifiant :',
    '    help: {help}': '    aide : {help}',
    '  (default)': '  (défaut)',
    '    from {min} to {max}, step {step}': '    de {min} à {max}, pas {step}',
    '(offsets {offsets})': '(décalages {offsets})',
    '--accept: {offsets}: not a field copied into the APCB. Nothing is done.':
        '--accept : {offsets} : pas un champ copié dans l\'APCB. Rien n\'est fait.',
    '--reads: at least 2, so that the reads are compared.':
        '--reads : au moins 2, pour que les lectures soient comparées.',
    'a BIOS image (.bin)': 'une image du BIOS (.bin)',
    'a catalog (.json), made by the catalog command': 'un catalogue (.json), fait par la commande catalog',
    'a dated folder of backups': 'un dossier daté de sauvegardes',
    'identifier (Variable:0xoffset) or exact prompt of the setting':
        'identifiant (Variable:0xdécalage) ou intitulé exact du réglage',
    'the catalog to write (.json)': 'le catalogue à écrire (.json)',
    'the image to write (.bin)': 'l\'image à écrire (.bin)',
    'the label of an option, or a number': 'l\'intitulé d\'une option, ou un nombre',
    'the name of the variable, or NAME-GUID': 'le nom de la variable, ou NOM-GUID',
    'words searched in the prompt, the help and the identifier':
        'mots cherchés dans l\'intitulé, l\'aide et l\'identifiant',
    'write; without it, a dry run that writes nothing': 'écrire ; sans cette option, une simulation qui n\'écrit rien',

    # --- efivars.py ---------------------------------------------------------------
    'read back differs from what was written': 'relecture différente de ce qui a été écrit',
    'manifest without a list of variables: {path}': 'manifeste sans liste de variables : {path}',
    '{n} variables named {name} in the backup: give NAME-GUID, as the backup files are named':
        '{n} variables nommées {name} dans la sauvegarde : donnez NOM-GUID, comme sont nommés les '
        'fichiers de la sauvegarde',
    'no variable {name} in the backup': 'aucune variable {name} dans la sauvegarde',
    'incomplete manifest for {name}: {folder}': 'manifeste incomplet pour {name} : {folder}',
    'truncated, or hash different from the manifest: {file}': 'tronquée, ou empreinte différente du manifeste : {file}',
    'variable unreadable: {name}-{guid}': 'variable illisible : {name}-{guid}',
    '{name} changed since it was read: nothing is written': '{name} a changé depuis la lecture : rien n\'est écrit',
    'different size: {before} -> {after} bytes': 'taille différente : {before} -> {after} octets',
    'attributes 0x{attributes:x}: the variable cannot be changed from the operating system':
        'attributs 0x{attributes:x} : la variable n\'est pas modifiable depuis le système',
    '{name} is written and read back, but: {problem}': '{name} est écrite et relue, mais : {problem}',
    'manifest unreadable: {path}: {error}': 'manifeste illisible : {path} : {error}',
    'backup unreadable: {error}': 'sauvegarde illisible : {error}',
    'variable missing: {name}-{guid}': 'variable absente : {name}-{guid}',
    'chattr {option} {path} failed: {error}': 'chattr {option} {path} a échoué : {error}',
    'writing {name} refused by the system: {error}': 'écriture de {name} refusée par le système : {error}',
    'immutable attribute not set back ({error})': 'attribut immuable non remis ({error})',
    'another bios-settings is already writing these variables (lock {path}): nothing is written':
        'un autre bios-settings écrit déjà dans ces variables (verrou {path}) : rien n\'est écrit',
    'partial write: {n} bytes of {total}': 'écriture partielle : {n} octets sur {total}',
    'the copy read back differs from the variable': 'la copie relue diffère de la variable',

    # --- exports.py -------------------------------------------------------------------
    'this is not a bios-settings export': 'ce n\'est pas un export de bios-settings',
    'export without a machine or without a list of settings': 'export sans machine ou sans liste de réglages',
    'value {value!r}: neither a label nor a number': 'valeur {value!r} : ni un libellé ni un nombre',
    'export in version {version!r}, the tool reads version {expected}':
        'export en version {version!r}, l\'outil lit la version {expected}',
    'unreadable JSON: {error}': 'JSON illisible : {error}',
    'setting no. {n}: not an object': 'réglage n° {n} : pas un objet',
    'setting no. {n} ({id}): without {fields}': 'réglage n° {n} ({id}) : sans {fields}',
    'setting no. {n} ({id}): offset or width not an integer': 'réglage n° {n} ({id}) : décalage ou largeur non entier',
    '{setting}: not in the catalog (another BIOS?)': '{setting} : absent du catalogue (autre BIOS ?)',
    '{setting}: the catalog calls it "{prompt}" (another BIOS?)':
        '{setting} : le catalogue l\'appelle « {prompt} » (autre BIOS ?)',
    '{setting}: present twice, with two values': '{setting} : présent deux fois, avec deux valeurs',
    '{setting}: variable {variable} {reason}': '{setting} : variable {variable} {reason}',
    '"{value}" is neither an option nor a number': '« {value} » n\'est ni une option ni un nombre',
    'setting no. {n} ({id}): variable or GUID not a text': 'réglage n° {n} ({id}) : variable ou GUID qui n\'est pas un texte',

    # --- image.py -----------------------------------------------------------------------
    'HiiDB variable of {n} bytes, 8 expected': 'variable HiiDB de {n} octets, 8 attendus',
    'HII database of {n} bytes: implausible': 'base HII de {n} octets : invraisemblable',
    '0x{address:x} (+{size}) is not in a reserved range of {iomem}':
        '0x{address:x} (+{size}) n\'est pas dans une zone réservée de {iomem}',
    'HiiDB variable unreadable: {error}': 'variable HiiDB illisible : {error}',
    'reading {mem} refused: {error}': 'lecture de {mem} refusée : {error}',
    'read interrupted at 0x{at:x}': 'lecture interrompue à 0x{at:x}',

    # --- session.py ---------------------------------------------------------------------
    'read-only in the BIOS (READ_ONLY)': 'en lecture seule dans le BIOS (READ_ONLY)',
    'grayed out by the BIOS in the current state': 'grisé par le BIOS dans l\'état actuel',
    'hidden by the BIOS in the current state (the c key shows hidden settings)':
        'caché par le BIOS dans l\'état actuel (la touche c montre les réglages cachés)',
    '0x{value:x} does not fit in {width} byte(s)': '0x{value:x} ne tient pas sur {width} octet(s)',
    'the backup failed: nothing is written': 'la sauvegarde a échoué : rien n\'est écrit',
    'shares bytes of {variable} with the pending change of "{other}": undo that one first':
        'partage des octets de {variable} avec le changement en attente de « {other} » : annulez d\'abord '
        'celui-ci',
    '{name}: two changes share the bytes at offset 0x{offset:x}: nothing is written':
        '{name} : deux changements partagent les octets à l\'offset 0x{offset:x} : rien n\'est écrit',
    '0x{value:x} is not an option the BIOS allows': '0x{value:x} n\'est pas une option permise par le BIOS',
    'invisible to the operating system': 'invisible pour le système',
    'variable {name}: {reason}': 'variable {name} : {reason}',
    'variable {name}: attributes 0x{attributes:x}, cannot be changed from the operating system':
        'variable {name} : attributs 0x{attributes:x}, pas modifiable depuis le système',
    ': nothing is written': ' : rien n\'est écrit',
    '0x{value:x} out of the BIOS bounds: {min} to {max}, step {step}':
        '0x{value:x} hors des bornes du BIOS : {min} à {max}, pas {step}',
    'signed number ({min} to {max}): the tool does not change it':
        'nombre signé ({min} à {max}) : l\'outil ne le modifie pas',
    '{n} bytes, the catalog expects {size}': '{n} octets, le catalogue en attend {size}',
    'red list ({names}), risk not accepted: nothing is written':
        'liste rouge ({names}), risque non accepté : rien n\'est écrit',
    '{name} changed since it was read': '{name} a changé depuis la lecture',
    '{name}: {reason}: nothing is written': '{name} : {reason} : rien n\'est écrit',
    '{name}: attributes 0x{attributes:x}, cannot be changed from the operating system':
        '{name} : attributs 0x{attributes:x}, pas modifiable depuis le système',
    '{name}: bytes changed outside the settings: {offsets}': '{name} : octets modifiés hors des réglages : {offsets}',
    ': nothing is written. The values are read again: check the changes, then write again.':
        ' : rien n\'est écrit. Les valeurs sont relues : vérifiez les changements, puis écrivez de nouveau.',
    'interrupted (Ctrl-C)': 'interrompu (Ctrl-C)',
    '{width} byte(s) at offset {offset}, beyond the end of the variable ({size} bytes)':
        '{width} octet(s) au décalage {offset}, au-delà de la fin de la variable ({size} octets)',

    # --- sources.py ---------------------------------------------------------------------
    'Decompressing the volumes': 'Décompression des volumes',
    'Decoding the menus': 'Décodage des menus',
    "this machine's chip": 'puce de cette machine',
    'catalog': 'catalogue',
    'This catalog does not say on which machine it was built: build it again on this machine with the catalog '
    'command.':
        'Ce catalogue ne dit pas sur quelle machine il a été construit : refaites-le sur cette machine avec '
        'la commande catalog.',
    'no UEFI volume: this is not a BIOS image': 'aucun volume UEFI : ce n\'est pas une image de BIOS',
    'this JSON is not a bios-settings catalog': 'ce JSON n\'est pas un catalogue de bios-settings',
    'catalog of an earlier version (reglages-bios): build it again with "bios-settings catalog IMAGE OUTPUT", '
    'or read the chip from the interface':
        'catalogue d\'une version antérieure (reglages-bios) : refaites-le avec « bios-settings catalog '
        'IMAGE SORTIE », ou lisez la puce depuis l\'interface',
    'this catalog lacks the menu tree: build it again with the catalog command':
        'ce catalogue n\'a pas l\'arborescence des menus : refaites-le avec la commande catalog',
    'Reading the file': 'Lecture du fichier',
    '{field} {reference!r} in the catalog, {current!r} here': '{field} {reference!r} dans le catalogue, {current!r} ici',
    '{field} {reference!r} in the backup, {current!r} here': '{field} {reference!r} dans la sauvegarde, {current!r} ici',
    '{field} {reference!r} in the export, {current!r} in the catalog':
        '{field} {reference!r} dans l\'export, {current!r} dans le catalogue',
    '{n} line(s) of text taken from the memory of the BIOS': '{n} ligne(s) de texte reprise(s) de la mémoire du BIOS',
    '{iomem} does not announce the ff000000-ffffffff window of the chip':
        '{iomem} n\'annonce pas la fenêtre ff000000-ffffffff de la puce',
    '{mem} unreadable: the tool must run as root': '{mem} illisible : il faut lancer l\'outil en root',
    "The image does not carry the version of the running BIOS ({version!r}): it most likely comes from another "
    "BIOS. Read this machine's chip instead.":
        'L\'image ne porte pas la version du BIOS en marche ({version!r}) : elle vient sans doute d\'un '
        'autre BIOS. Lisez plutôt la puce de cette machine.',
    'Catalog built on another machine or under another BIOS ({mismatches}): build it again on this machine '
    'with the catalog command.':
        'Catalogue construit sur une autre machine ou sous un autre BIOS ({mismatches}) : refaites-le sur '
        'cette machine avec la commande catalog.',
    'Reading the chip ({k}/{n})': 'Lecture de la puce ({k}/{n})',
    '{n} reads of the chip, different contents: nothing is decoded':
        '{n} lectures de la puce, des contenus différents : rien n\'est décodé',
    'BIOS texts in memory not read ({error})': 'Textes du BIOS en mémoire non lus ({error})',
    '{n} MiB: too big for a chip image or a catalog': '{n} Mio : trop gros pour une image de puce ou un catalogue',
    'missing or wrong fields: {fields}': 'champs absents ou erronés : {fields}',
    'not an object': 'pas un objet',
    'question no. {n} of the catalog: {problem}': 'question n° {n} du catalogue : {problem}',
    'form set no. {n} of the catalog: {problem}': 'jeu de formulaires n° {n} du catalogue : {problem}',
    'the menu tree of the catalog is not a list': 'l\'arborescence des menus du catalogue n\'est pas une liste',
    'catalog in format {format!r} version {version!r}, the tool reads {expected!r} version {expected_version}':
        'catalogue au format {format!r} version {version!r}, l\'outil lit {expected!r} version {expected_version}',
    'variable name {name!r} not allowed': 'nom de variable {name!r} refusé',
    'GUID {guid!r} not allowed': 'GUID {guid!r} refusé',
    'manifest of {folder}: {problem}': 'manifeste de {folder} : {problem}',
    'manifest of {folder}: file {file!r} outside the backup':
        'manifeste de {folder} : fichier {file!r} hors de la sauvegarde',
    '{file} is not a plain file': '{file} n\'est pas un fichier ordinaire',
    'more than {blocks} decompressed volumes or {mib} MiB: not a BIOS image':
        'plus de {blocks} volumes décompressés ou de {mib} Mio : ce n\'est pas une image de BIOS',
    'the backup does not hold the variables as read: nothing is written':
        'la sauvegarde ne contient pas les variables telles que lues : rien n\'est écrit',
    '{name}, read by the display conditions, changed since it was read':
        '{name}, que lisent les conditions d\'affichage, a changé depuis la lecture',
    'Changes no longer allowed, dropped: {settings}.': 'Changements qui ne sont plus permis, abandonnés : {settings}.',
    '{width} byte(s) at offset {offset}': '{width} octet(s) au décalage {offset}',

    # --- tui.py -----------------------------------------------------------------------------
    '(at boot)': '(au démarrage)',
    'list of choices (ONE_OF)': 'liste de choix (ONE_OF)',
    'number (NUMERIC)': 'nombre (NUMERIC)',
    'checkbox (CHECKBOX)': 'case à cocher (CHECKBOX)',
    'y': 'o',
    'risk': 'risque',
    'GiB': 'Gio',
    'MiB': 'Mio',
    'KiB': 'Kio',
    '{n} B': '{n} o',
    '{n:.1f} {unit}': '{n:.1f} {unit}',
    'arrows': 'flèches',
    'BIOS menus': 'Menus du BIOS',
    'unreadable': 'illisible',
    'bit field: not handled': 'champ de bits : non pris en charge',
    'Help': 'Aide',
    'unknown': 'inconnu',
    'Copied into the APCB, no effect until "apcb-checksum --update --apply":':
        'Recopiés dans l\'APCB, sans effet jusqu\'à « apcb-checksum --update --apply » :',
    'Written and read back': 'Écrit et relu',
    'Search: ': 'Chercher : ',
    'Reading the BIOS': 'Lecture du BIOS',
    'BIOS image': 'image du BIOS',
    'BIOS of unknown version': 'BIOS de version inconnue',
    'choose': 'choisir',
    'Enter': 'Entrée',
    'open': 'ouvrir',
    'Esc': 'Échap',
    'back': 'retour',
    'search': 'chercher',
    'help': 'aide',
    'all keys': 'toutes les touches',
    'hidden settings': 'cachés',
    'hidden': 'caché',
    'undo': 'annuler',
    'Window too small (60 × 12 at least)': 'Fenêtre trop petite (60 × 12 au minimum)',
    '(empty)': '(vide)',
    'Value': 'Valeur',
    'Technical details': 'Détails techniques',
    'Identifier': 'Identifiant',
    'Variable': 'Variable',
    'Type': 'Type',
    'Flags': 'Drapeaux',
    'Menu': 'Menu',
    'The keys': 'Les touches',
    'Moving': 'Se déplacer',
    'choose a line': 'choisir une ligne',
    'Page ↑ ↓': 'Page ↑ ↓',
    'a page up or down': 'une page plus haut ou plus bas',
    'Home, End': 'Début, Fin',
    'first or last line': 'première ou dernière ligne',
    'Enter, →': 'Entrée, →',
    'open a menu, or choose the value of a setting': 'ouvrir un menu, ou choisir la valeur d\'un réglage',
    'Esc, ←': 'Échap, ←',
    'back to the previous menu': 'revenir au menu précédent',
    'Reading': 'Lire',
    'read the whole sheet of the selected setting': 'lire en entier la fiche du réglage sélectionné',
    'search a setting by its prompt, its help or its identifier':
        'chercher un réglage par son intitulé, son aide ou son identifiant',
    'also show the settings the BIOS hides (marked c)': 'montrer aussi les réglages que le BIOS cache (marqués c)',
    'Changing': 'Changer',
    'undo the pending change of the selected setting': 'annuler le changement en attente du réglage sélectionné',
    'sum up the changes; with --write, write them': 'récapituler les changements ; avec --write, les écrire',
    'The marks': 'Les marques',
    'change pending, not written yet': 'changement en attente, pas encore écrit',
    'setting the BIOS hides in the current state': 'réglage que le BIOS cache dans l\'état actuel',
    'condition the tool cannot evaluate': 'condition que l\'outil ne peut pas évaluer',
    'Nothing is written while browsing. F10 sums up the changes; in write mode, it asks for confirmation, backs '
    'up the variables, writes, then reads back.':
        'Rien n\'est écrit pendant la navigation. F10 récapitule les changements ; en écriture, il demande '
        'confirmation, sauvegarde les variables, écrit puis relit.',
    'The other settings: take effect at the next boot.': 'Les autres réglages prennent effet au prochain démarrage.',
    'Flags unknown: build the catalog again to see the settings with a callback.':
        'Drapeaux inconnus : refaites le catalogue pour voir les réglages à callback.',
    'Red list: restoring this backup assumes that the machine boots':
        'Liste rouge : restaurer cette sauvegarde suppose que la machine démarre',
    'and stays reachable. Otherwise, other way back:': 'et reste joignable. Sinon, autre retour :',
    'No change pending': 'Aucun changement en attente',
    'Pending changes (read-only)': 'Changements en attente (lecture seule)',
    'Write {n} change(s) to the BIOS?': 'Écrire {n} changement(s) dans le BIOS ?',
    'Nothing is written': 'Rien n\'est écrit',
    'Written. For the settings copied into the APCB: apcb-checksum --update --apply.':
        'Écrit. Pour les réglages recopiés dans l\'APCB : apcb-checksum --update --apply.',
    'Written. Check the effect at the next boot.': 'Écrit. Vérifiez l\'effet au prochain démarrage.',
    'Read the BIOS of this motherboard': 'Lire le BIOS de cette carte mère',
    'Reads the chip through memory (/dev/mem), twice, then decodes its menus. Nothing is written, neither to the '
    'BIOS nor to the disk.':
        'Lit la puce par la mémoire (/dev/mem), deux fois, puis décode ses menus. Rien n\'est écrit, ni dans '
        'le BIOS ni sur le disque.',
    'Open a file…': 'Ouvrir un fichier…',
    'A BIOS image (.bin, .rom) or a catalog (.json) built earlier.':
        'Une image du BIOS (.bin, .rom) ou un catalogue (.json) déjà construit.',
    'Quit': 'Quitter',
    'WRITE': 'ÉCRITURE',
    'READ-ONLY': 'LECTURE SEULE',
    'the BIOS settings, from Linux': 'les réglages du BIOS, depuis Linux',
    'Window too small (56 × 16 at least)': 'Fenêtre trop petite (56 × 16 au minimum)',
    'This machine': 'Cette machine',
    'Board': 'Carte',
    'What do you want to do?': 'Que voulez-vous faire ?',
    'Writing impossible': 'Écriture impossible',
    'Texts filled by the BIOS at boot': 'Textes remplis par le BIOS au démarrage',
    'open a BIOS image or a catalog': 'ouvrir une image du BIOS ou un catalogue',
    'Open a file': 'Ouvrir un fichier',
    'Search "{pattern}"': 'Recherche « {pattern} »',
    '(form not found)': '(formulaire introuvable)',
    'write': 'écrire',
    'sum up': 'récapituler',
    'home': 'accueil',
    'quit': 'quitter',
    '{n} item(s)': '{n} élément(s)',
    '{n} result(s)': '{n} résultat(s)',
    'The BIOS gives no help for this setting.': 'Le BIOS ne donne pas d\'aide pour ce réglage.',
    'Current': 'Actuelle',
    'Default': 'Par défaut',
    'Range': 'Plage',
    'Changeable': 'Modifiable',
    'BIOS flags unknown: the catalog was built before they were recorded. Build it again with the catalog '
    'command to see them.':
        'Drapeaux du BIOS inconnus : le catalogue est antérieur à leur relevé. Refaites-le avec la commande '
        'catalog pour les voir.',
    'Copied into the APCB: no effect until the checksum is computed again (command '
    '"apcb-checksum --update --apply").':
        'Recopié dans l\'APCB : sans effet tant que la somme de contrôle n\'est pas recalculée (commande '
        '« apcb-checksum --update --apply »).',
    'Hidden by the BIOS in the current state: shown because the c key shows hidden settings.':
        'Caché par le BIOS dans l\'état actuel : montré parce que la touche c affiche les réglages cachés.',
    'Perhaps grayed out by the BIOS: a condition the tool cannot evaluate.':
        'Peut-être grisé par le BIOS : condition que l\'outil ne peut pas évaluer.',
    '(untitled)': '(sans titre)',
    'Display subject to a condition the tool cannot evaluate.':
        'Affichage soumis à une condition que l\'outil ne peut pas évaluer.',
    'back to the home screen': 'revenir à l\'accueil',
    'No visible option': 'Aucune option visible',
    'The variables are backed up first.': 'Une sauvegarde des variables est faite avant.',
    'Failure while writing': 'Échec en cours d\'écriture',
    'Failure': 'Échec',
    'Any key to go back.': 'Une touche pour revenir.',
    'confirm': 'valider',
    'shortcuts': 'raccourcis',
    'Mode': 'Mode',
    'write: F10 writes to the BIOS, after confirmation': 'écriture : F10 écrit dans le BIOS, après confirmation',
    'read-only: nothing will be written': 'lecture seule : rien ne sera écrit',
    'to be able to write, run again with --write': 'pour pouvoir écrire, relancez avec --write',
    'Impossible': 'Impossible',
    'Decoding failed': 'Échec du décodage',
    'Preparing': 'Préparation',
    'Catalog unusable': 'Catalogue inutilisable',
    'parent folder': 'dossier parent',
    'No recognized file here ("." shows everything).': 'Aucun fichier reconnu ici (« . » pour tout montrer).',
    'Red list: type {word} to write, Enter alone to give up: ':
        'Liste rouge : tapez {word} pour écrire, Entrée seule pour renoncer : ',
    'BIOS {version}': 'BIOS {version}',
    'Pending': 'En attente',
    'yes, but F10 only writes with --write': 'oui, mais F10 n\'écrit qu\'avec --write',
    'Good to know': 'À savoir',
    '{name}, offset 0x{offset:x}, {width} byte(s)': '{name}, décalage 0x{offset:x}, {width} octet(s)',
    'Possible choices ({n})': 'Choix possibles ({n})',
    'Read-only: the BIOS does not let this setting change.':
        'Lecture seule : le BIOS ne permet pas de changer ce réglage.',
    'Setting with a callback: in the BIOS screen, changing it runs driver code, which may change others. The '
    'tool writes only this one.':
        'Réglage à callback : dans l\'écran du BIOS, le changer exécute du code du pilote, qui peut en '
        'modifier d\'autres. L\'outil n\'écrit que celui-ci.',
    'The BIOS asks for a reboot after it is changed.': 'Le BIOS demande un redémarrage quand ce réglage change.',
    'Perhaps hidden by the BIOS: the condition depends on a variable the operating system does not see.':
        'Peut-être caché par le BIOS : la condition dépend d\'une variable que le système ne voit pas.',
    'Enter to open this menu.': 'Entrée pour ouvrir ce menu.',
    'Reference to a form not found in the image.': 'Lien vers un formulaire introuvable dans l\'image.',
    'Value filled by the driver when the BIOS shows this screen: neither the image nor the memory of the BIOS '
    'holds it.':
        'Valeur remplie par le pilote quand le BIOS affiche cet écran : ni l\'image ni la mémoire du BIOS '
        'ne la contiennent.',
    'Not changeable: {reason}': 'Non modifiable : {reason}',
    '{prompt} ({min} to {max}, step {step}): ': '{prompt} ({min} à {max}, pas {step}) : ',
    'red list': 'liste rouge',
    'The backups are on a memory filesystem ({kind}): they will not survive a reboot.':
        'Les sauvegardes sont sur un système de fichiers en mémoire ({kind}) : elles ne survivront pas à un '
        'redémarrage.',
    'Nothing for "{pattern}"': 'Aucun résultat pour « {pattern} »',
    'The BIOS settings, from Linux': 'Les réglages du BIOS, depuis Linux',
    'The menus open read-only.': 'Les menus s\'ouvrent en lecture seule.',
    'Any key to continue.': 'Une touche pour continuer.',
    'type a path': 'taper un chemin',
    'home folder': 'dossier personnel',
    'Opening {name}': 'Ouverture de {name}',
    'close': 'fermer',
    '↑↓ ⏎ choose · Esc cancel': '↑↓ ⏎ choisir · Échap annuler',
    'Enter: choose': 'Entrée : choisir',
    '{n} change(s) pending': '{n} changement(s) en attente',
    '{glyph} more: key i': '{glyph} suite : touche i',
    'unreadable: variable {name}, {reason}': 'illisible : variable {name}, {reason}',
    'from {min} to {max}, in steps of {step}': 'de {min} à {max}, par pas de {step}',
    'no: {reason}': 'non : {reason}',
    'current': 'actuel',
    'pending': 'en attente',
    'default': 'défaut',
    'Red list: {reason}': 'Liste rouge : {reason}',
    'Possible way back: {recovery}': 'Retour possible : {recovery}',
    '{prompt}: {value} pending (F10 to sum up)': '{prompt} : {value} en attente (F10 pour récapituler)',
    '{prompt}: back to the current value': '{prompt} : revenu à la valeur actuelle',
    'Red list ({version}): the machine may no longer boot or be reachable.':
        'Liste rouge ({version}) : la machine peut ne plus démarrer ou ne plus être joignable.',
    'Started read-only: run again with --write to write.': 'Lancé en lecture seule : relancez avec --write pour écrire.',
    'Write interrupted. Variables written: {names}': 'Écriture interrompue. Variables écrites : {names}',
    'Backspace': 'Retour',
    'filter': 'filtrer',
    'show everything': 'tout montrer',
    '{first}-{last} of {n}': '{first}-{last} sur {n}',
    'scroll': 'défiler',
    'Page ↑↓': 'Page ↑↓',
    'page': 'page',
    '{yes}: yes    any other key: no': '{yes} : oui    toute autre touche : non',
    '{value} (not written yet)': '{value} (pas encore écrite)',
    'Section title.': 'Titre de section.',
    '"{text}" is not a number': '« {text} » n\'est pas un nombre',
    'The red list only applies to {version}; under the BIOS {bios!r}, no dangerous setting is flagged.':
        'La liste rouge ne vaut que pour {version} ; sous le BIOS {bios!r}, aucun réglage dangereux n\'est '
        'signalé.',
    '{n} file(s)': '{n} fichier(s)',
    '{n} file(s) recognized': '{n} fichier(s) reconnu(s)',
    'Reading the chip impossible: {reason}': 'Lecture de la puce impossible : {reason}',
    'Settings with a callback (CALLBACK): in the BIOS screen, changing them runs driver code, which may change '
    'others; the tool writes only these: {names}.':
        'Réglages à callback (CALLBACK) : dans l\'écran du BIOS, les changer exécute du code du pilote, qui '
        'peut en modifier d\'autres ; l\'outil n\'écrit que ceux-ci : {names}.',
    'Their changes are no longer pending; those of the others still are.':
        'Leurs changements ne sont plus en attente ; ceux des autres le restent.',
    'of {date}': 'du {date}',
    'Variables written: {names}': 'Variables écrites : {names}',
    'Backup: {folder}': 'Sauvegarde : {folder}',
    'Unavailable: {reason}': 'Indisponible : {reason}',
    '{name}: {n} byte(s) changed': '{name} : {n} octet(s) modifié(s)',
    'Keys': 'Touches',
    'Path: ': 'Chemin : ',
    'Hidden settings: shown (marked c)': 'Réglages cachés : affichés (marqués c)',
    'Hidden settings: masked': 'Réglages cachés : masqués',
    'Change undone': 'Changement annulé',
    'Not found: {path}': 'Introuvable : {path}',
    'Quit without writing?': 'Quitter sans écrire ?',
    'Back to the home screen without writing?': 'Revenir à l\'accueil sans écrire ?',
    '{n} change(s) will be lost.': '{n} changement(s) seront perdu(s).',

    # --- ds2501.py: the red list, translated when shown -----------------------------------
    'turns off the SATA controller of the chip (0000:09:00.0): the drives attached to it disappear, and '
    'everything stored on them.':
        'coupe le contrôleur SATA de la puce (0000:09:00.0) : les disques qui y sont branchés disparaissent, '
        'et tout ce qu\'ils contiennent.',
    'if the system starts from another drive (NVMe), restore over SSH; if the tool or its backups were on the '
    'SATA drives, mount another copy first.':
        'si le système démarre sur un autre disque (NVMe), restaurer par SSH ; si l\'outil ou ses sauvegardes '
        'étaient sur les disques SATA, en monter d\'abord une autre copie.',
    'turns off a USB controller: a USB boot drive and any USB keyboard may disappear.':
        'coupe un contrôleur USB : une clé de démarrage USB et tout clavier USB peuvent disparaître.',
    'if the system starts from an NVMe drive: restore over the network (SSH); but no local USB keyboard any '
    'more, nor a USB rescue drive.':
        'si le système démarre sur un NVMe : restaurer par le réseau (SSH) ; mais plus de clavier USB local, '
        'ni de clé USB de secours.',
    'ambiguous label and no help: one of its values turns off a USB port, perhaps the one of a boot drive or '
    'of the keyboard.':
        'intitulé ambigu et sans aide : une de ses valeurs coupe un port USB, peut-être celui d\'une clé de '
        'démarrage ou du clavier.',
    'turns off a USB port, perhaps the one of a boot drive or of the keyboard.':
        'coupe un port USB, peut-être celui d\'une clé de démarrage ou du clavier.',
    'on screen, Custom also fills the voltage (Pstate0 VID, 0x39) and the frequency (0x115) from the processor; '
    'the tool writes only this choice and leaves them at 0xff and 0 MHz: effect at boot unknown.':
        'à l\'écran, Custom remplit aussi la tension (Pstate0 VID, 0x39) et la fréquence (0x115) depuis le '
        'processeur ; l\'outil n\'écrit que ce choix et les laisse à 0xff et 0 MHz : effet au démarrage inconnu.',
    'if the machine no longer boots: no established way back, clearing the CMOS has no demonstrated effect on '
    'the variables; what is left is an SPI programmer and an image of the chip kept off the machine.':
        'si la machine ne démarre plus : aucun retour établi, le clear CMOS n\'a pas d\'effet démontré sur les '
        'variables ; reste un programmateur SPI et une image de la puce gardée hors de la machine.',
    'switches the NVMe drives to RAID mode: the boot drive and the others may disappear.':
        'fait passer les NVMe en mode RAID : le disque de démarrage et les autres peuvent disparaître.',
    'if only the network is missing: local console (screen, USB keyboard), then restore; if the boot NVMe drive '
    'is missing: the BIOS may fall back on another boot device, without the tool or its backups if they were on '
    'the lost drive; otherwise, an SPI programmer and an image of the chip kept off the machine.':
        'si seul le réseau manque : console locale (écran, clavier USB), puis restaurer ; si le NVMe de '
        'démarrage manque : le BIOS peut retomber sur un autre périphérique de démarrage, sans l\'outil ni ses '
        'sauvegardes s\'ils étaient sur le disque perdu ; sinon, un programmateur SPI et une image de la puce '
        'gardée hors de la machine.',
    'power and width of the SSD slot ("SSD x1" turns off WWAN, LAN and WLAN): an NVMe drive or the network '
    'card may disappear.':
        'alimentation et largeur du connecteur SSD (« SSD x1 » coupe WWAN, LAN et WLAN) : un NVMe ou la '
        'carte réseau peuvent disparaître.',
    'power and width of the DT slot; on screen, x2 and x4 also turn off WWAN, LAN or WLAN, which the tool does '
    'not reproduce: an NVMe drive or the network card may disappear.':
        'alimentation et largeur du connecteur DT ; à l\'écran, x2 et x4 coupent aussi WWAN, LAN ou WLAN, ce '
        'que l\'outil ne reproduit pas : un NVMe ou la carte réseau peuvent disparaître.',
    'power of the LAN: the network card may disappear.': 'alimentation du LAN : la carte réseau peut disparaître.',
    'turns off the power of the EVAL slot: an NVMe drive or the network card may depend on it.':
        'coupe l\'alimentation du connecteur EVAL : un NVMe ou la carte réseau peuvent en dépendre.',
    'clocks of the PCIe ports the BIOS deems unused: an NVMe drive or the network card may lose theirs.':
        'horloges des ports PCIe que le BIOS juge inutilisés : un NVMe ou la carte réseau peuvent perdre la leur.',
    'PCIe clock management (CLKREQ#) of a slot: a device that does not handle it loses its clock; an NVMe drive '
    'or the network card may disappear.':
        'gestion de l\'horloge PCIe (CLKREQ#) d\'un connecteur : un périphérique qui ne la gère pas perd son '
        'horloge ; un NVMe ou la carte réseau peuvent disparaître.',
    'the BIOS screen also writes this voltage to the CMOS, the tool only to the variable: it is unknown which '
    'one boot applies, and a wrong memory voltage can prevent booting.':
        'l\'écran du BIOS écrit aussi cette tension dans le CMOS, l\'outil seulement la variable : on ignore '
        'laquelle le démarrage applique, et une tension de la mémoire fausse peut empêcher le démarrage.',
    'if the machine boots: restore; otherwise, nothing establishes that clearing the CMOS resets the variable; '
    'what is left is an SPI programmer and an image of the chip kept off the machine.':
        'si la machine démarre : restaurer ; sinon, rien n\'établit que le clear CMOS remette la variable ; '
        'reste un programmateur SPI et une image de la puce gardée hors de la machine.',
    'endless wait for a key at the BIOS prompt (BIOS help: 65535): the system no longer starts, so no network '
    'either.':
        'attente sans fin d\'une touche à l\'invite du BIOS (aide du BIOS : 65535) : le système ne démarre '
        'plus, donc plus de réseau.',
    'a key on a keyboard plugged into the machine should resume booting (assumed); then restore, or '
    'efibootmgr -t 1.':
        'une touche sur un clavier branché à la machine devrait relancer le démarrage (supposé) ; ensuite, '
        'restaurer, ou efibootmgr -t 1.',
}
