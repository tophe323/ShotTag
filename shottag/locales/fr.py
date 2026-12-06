"""Français."""

MESSAGES = {
    # --- Window, pages, buttons
    "Choose folder…": "Choisir un dossier…",
    "Choose the folder with your photos and videos": "Choisissez le dossier de vos photos et vidéos",
    "No folder chosen": "Aucun dossier choisi",
    "Reading your photos and videos…": "Lecture de vos photos et vidéos…",
    "Stop": "Arrêter",
    "Dates": "Dates",
    "Places": "Lieux",
    "People": "Personnes",
    "Favourites": "Favoris",
    "Journal and undo": "Journal et annulation",
    "File": "Fichier",
    "Now": "Actuel",
    "Proposed": "Proposé",
    "Why": "Pourquoi",
    "State": "État",
    "To review": "À vérifier",
    "Accepted": "Accepté",
    "Rejected": "Refusé",
    "Written": "Écrit",
    "Failed": "Échec",
    "Ready": "Prêt",
    "Accept (A)": "Accepter (A)",
    "Reject (R)": "Refuser (R)",
    "Accept the whole group (Shift+A)": "Accepter tout le groupe (Maj+A)",
    "Reject the whole group (Shift+R)": "Refuser tout le groupe (Maj+R)",
    "Next group (N)": "Groupe suivant (N)",
    "Choose a group on the left. A accepts, R rejects, Shift+A accepts the whole group, "
    "N goes to the next group. Nothing is written until you press Write.":
        "Choisissez un groupe à gauche. A accepte, R refuse, Maj+A accepte tout le groupe, "
        "N passe au groupe suivant. Rien n'est écrit avant d'appuyer sur Écrire.",
    "Beside each file, in a .xmp sidecar (the original is not touched)":
        "À côté de chaque fichier, dans un fichier .xmp (l'original n'est pas modifié)",
    "In the file itself, after a backup copy": "Dans le fichier lui-même, après une copie de sauvegarde",
    "Check before writing": "Vérifier avant d'écrire",
    "Writing…": "Écriture…",
    # --- Journal
    "Every write is listed here with the old values. Undo puts the files of a batch back "
    "exactly as they were, checked by hash.":
        "Chaque écriture est listée ici avec les anciennes valeurs. Annuler remet les fichiers d'un lot "
        "exactement comme avant, vérifiés par empreinte (hash).",
    "Undo this batch": "Annuler ce lot",
    "Undo": "Annuler",
    "Batch": "Lot",
    "When": "Quand",
    "Where": "Où",
    "Files written": "Fichiers écrits",
    "Undone": "Annulé le",
    "Put back every file of batch {n} as it was before?": "Remettre chaque fichier du lot {n} comme avant ?",
    # --- Why a value is proposed
    "The file has no date.": "Le fichier n'a pas de date.",
    "The camera's clock was never set ({old}).": "L'horloge de l'appareil n'a jamais été réglée ({old}).",
    "The file says {old}, outside the folder's dates.": "Le fichier indique {old}, hors des dates du dossier.",
    'Recognised from the scenery by {ai}: {place}.': "Reconnu d'après le paysage par {ai} : {place}.",
    "From Google Takeout ({file}).": "D'après Google Takeout ({file}).",
    "Face matches {name} ({score} %).": "Visage reconnu : {name} ({score} %).",
    # --- Results of a write
    "Written in the file.": "Écrit dans le fichier.",
    "Written in the sidecar {name}.": "Écrit dans le fichier annexe {name}.",
    "Not possible: a {ext} file cannot store this. Nothing was written.":
        "Impossible : un fichier {ext} ne peut pas contenir cette information. Rien n'a été écrit.",
    "Failed, file restored: {error}": "Échec, fichier remis en état : {error}",
    "Failed and the file could NOT be restored: {error}": "Échec, et le fichier n'a PAS pu être remis en état : {error}",
    "Read back different from what was written: {problems}": "La relecture diffère de ce qui a été écrit : {problems}",
    "Restored.": "Remis en état.",
    "Not restored: the file changed after ShotTag wrote it.":
        "Non remis en état : le fichier a changé depuis que ShotTag l'a écrit.",
    "Not restored: its backup is missing or damaged.": "Non remis en état : sa sauvegarde manque ou est abîmée.",
    "Not restored: the restored file does not match the original's hash.":
        "Non remis en état : le fichier remis ne correspond pas à l'empreinte de l'original.",
    # --- People
    'Find faces': 'Chercher les visages',
    'Name of the person chosen above, then Enter': 'Nom de la personne choisie ci-dessus, puis Entrée',
    'Name': 'Nommer',
    'Faces not named yet, most frequent first. They never leave this computer.': "Visages pas encore nommés, les plus fréquents d'abord. Ils ne quittent jamais cet ordinateur.",
    'Faces are read on the graphics card (CUDA), on this computer only.': 'Les visages sont lus par la carte graphique (CUDA), sur cet ordinateur uniquement.',
    'No usable NVIDIA graphics card was found, so faces are read on the processor, much more slowly.': "Aucune carte graphique NVIDIA utilisable n'a été trouvée, donc les visages sont lus par le processeur, beaucoup plus lentement.",
    'Looking for faces…': 'Recherche des visages…',
    'From the folder name “{text}”: {place}.': "D'après le nom du dossier « {text} » : {place}.",
    'From the folder name “{text}”: {place}. Also named: {others}.': "D'après le nom du dossier « {text} » : {place}. Aussi cité : {others}.",
    'Taken {minutes} min from {file}, which has a position.': 'Prise à {minutes} min de {file}, qui a une position.',
    # --- Places and AI
    'Add your {ai} key in Settings first.': "Ajoutez d'abord votre clé {ai} dans les Paramètres.",
    '{model}: ${inp} in, ${out} out per million tokens': '{model} : {inp} $ en entrée, {out} $ en sortie par million de jetons',
    'Estimated cost: at most {usd} US dollars.': 'Coût estimé : au plus {usd} dollars US.',
    'AI for places': 'IA pour les lieux',
    'Asking {ai}…': 'Question à {ai}…',
    'Each photo is sent small, without its metadata, with every face covered by a grey box.': 'Chaque photo est envoyée en petit, sans ses métadonnées, chaque visage caché par un rectangle gris.',
    'Prices checked on {date}. Keys are kept in Windows Credential Manager. Before a photo leaves this computer, every face on it is covered.': "Prix vérifiés le {date}. Les clés sont gardées dans le Gestionnaire d'identification de Windows. Avant qu'une photo quitte cet ordinateur, chaque visage y est caché.",
    'Ask {ai} where the photos without a place were taken…': 'Demander à {ai} où les photos sans lieu ont été prises…',
    '{ai} key': 'Clé {ai}',
    'Settings': 'Paramètres',
    '{ai} model': 'Modèle {ai}',
    'Every photo has a place or a proposal.': 'Chaque photo a un lieu ou une proposition.',
    "From the camera's own GPS track, copied where other programs read it.": "D'après la trace GPS de la caméra, recopiée là où les autres logiciels la lisent.",
}

PLURALS = {
    'Send {n} photo to {ai} ({model})?': ('Envoyer {n} photo à {ai} ({model}) ?', 'Envoyer {n} photos à {ai} ({model}) ?'),
    "{n} photo": ("{n} photo", "{n} photos"),
    "Write {n} accepted change…": ("Écrire {n} modification acceptée…", "Écrire {n} modifications acceptées…"),
    "Write {n} file": ("Écrire {n} fichier", "Écrire {n} fichiers"),
    "{n} file cannot hold these values and will be left alone.":
        ("{n} fichier ne peut pas contenir ces valeurs et ne sera pas modifié.",
         "{n} fichiers ne peuvent pas contenir ces valeurs et ne seront pas modifiés."),
    "{n} file read.": ("{n} fichier lu.", "{n} fichiers lus."),
    "{n} file restored.": ("{n} fichier remis en état.", "{n} fichiers remis en état."),
    "{n} file will be changed.": ("{n} fichier sera modifié.", "{n} fichiers seront modifiés."),
    "{n} file written.": ("{n} fichier écrit.", "{n} fichiers écrits."),
    "{n} proposal to review.": ("{n} proposition à vérifier.", "{n} propositions à vérifier."),
    "{n} to review": ("{n} à vérifier", "{n} à vérifier"),
}
