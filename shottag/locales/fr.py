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
    "From the folder name “{text}”.": "D'après le nom du dossier « {text} ».",
    "Recognised from the scenery by {ai}.": "Reconnu d'après le paysage par {ai}.",
    "From Google Takeout.": "D'après Google Takeout.",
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
    'No usable NVIDIA graphics card: faces are read on the processor, much slower.': 'Pas de carte graphique NVIDIA utilisable : les visages sont lus par le processeur, beaucoup plus lentement.',
    'Looking for faces…': 'Recherche des visages…',
}

PLURALS = {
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
