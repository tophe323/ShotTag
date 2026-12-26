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
    'In the file itself': 'Dans le fichier lui-même',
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
    "Day changes from {old_day} to {new_day}, to fit the folder “{folder}”.": "Le jour passe du {old_day} au {new_day}, pour correspondre au dossier « {folder} ».",
    "No date in the file. Its name gives one.": "Pas de date dans le fichier. Son nom en donne une.",
    "The file says {old_day}. Its name says {new_day}, which fits the folder “{folder}”.":
        "Le fichier indique le {old_day}. Son nom indique le {new_day}, ce qui correspond au dossier « {folder} ».",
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
    'Ask {ai} where the photos without a place were taken…': 'Demander à {ai} où les photos sans lieu ont été prises…',
    '{ai} key': 'Clé {ai}',
    'Settings': 'Paramètres',
    '{ai} model': 'Modèle {ai}',
    'Every photo has a place or a proposal.': 'Chaque photo a un lieu ou une proposition.',
    "From the camera's own GPS track, copied where other programs read it.": "D'après la trace GPS de la caméra, recopiée là où les autres logiciels la lisent.",
    # --- ClipShrink layout: steps, welcome, settings page
    'Find photos': 'Trouver les photos',
    'Find your photos and videos': 'Trouvez vos photos et vidéos',
    'Folder': 'Dossier',
    'Language': 'Langue',
    'Next: {page}  →': 'Suivant : {page}  →',
    'Photos': 'Photos',
    'Save': 'Enregistrer',
    'Videos': 'Vidéos',
    'Welcome to {app}': 'Bienvenue dans {app}',
    'Where to write': 'Où écrire',
    # --- Keywords and place text
    'Looked up offline from the position in the file.': "Trouvé hors ligne d'après la position enregistrée dans le fichier.",
    'Already in the file. Nothing was written.': "Déjà dans le fichier. Rien n'a été écrit.",
    # --- Picture check and journal copy
    '(from the journal copy beside the photos)': '(depuis la copie du journal à côté des photos)',
    'The journal copy beside the photos could not be saved: {error}': "La copie du journal à côté des photos n'a pas pu être enregistrée : {error}",
    'the picture could not be checked in this type of file, so the original was left as it was': "l'image n'a pas pu être vérifiée dans ce type de fichier, l'original a donc été laissé tel quel",
    'the picture or video data would have changed, so the original was left as it was': "l'image ou la vidéo aurait changé, l'original a donc été laissé tel quel",
    # --- 0.3 library layout and data folder
    '(synced by {service})': '(synchronisé par {service})',
    'Album folder': "Dossier d'album",
    'Choose a folder': 'Choisissez un dossier',
    'Choose…': 'Choisir…',
    'Data folder': 'Dossier des données',
    'Detect from my folders': 'Détecter depuis mes dossiers',
    'Event name': "Nom de l'évènement",
    'I accept that {service} keeps a copy of this data': "J'accepte que {service} garde une copie de ces données",
    'Into the next month': 'Sur deux mois',
    'Into the next year': 'Sur deux années',
    'Memes folder': 'Dossier des mèmes',
    'Move…': 'Déplacer…',
    'One day': 'Un jour',
    'Pictures root': 'Dossier des photos',
    'Same month': 'Même mois',
    'Screenshots folder': "Dossier des captures d'écran",
    "ShotTag keeps face fingerprints, people's names, the journal of every change and its indexes in this folder. It holds no photos.": 'ShotTag garde dans ce dossier les empreintes des visages, les noms des personnes, le journal de chaque modification et ses index. Il ne contient aucune photo.',
    "This folder is synced by {service}: your face fingerprints and people's names would be copied to its servers.": 'Ce dossier est synchronisé par {service} : les empreintes des visages et les noms des personnes seraient copiés sur ses serveurs.',
    'Use this folder': 'Utiliser ce dossier',
    'Variables: {YYYY} {MM} {DD} for the first day, {YYYY2} {MM2} {DD2} for the last day, {range} for the dates and {name} for the event. Everything else is your own text.': "Variables : {YYYY} {MM} {DD} pour le premier jour, {YYYY2} {MM2} {DD2} pour le dernier, {range} pour les dates et {name} pour l'évènement. Tout le reste est votre propre texte.",
    # --- 0.3 sorting
    'Album': 'Album',
    'Albums': 'Albums',
    'Check before moving': 'Vérifier avant de déplacer',
    'Check before moving…': 'Vérifier avant de déplacer…',
    'Choose the folder to sort': 'Choisissez le dossier à trier',
    'Choose the folder to sort first.': "Choisissez d'abord le dossier à trier.",
    'Choose the folder to sort…': 'Choisir le dossier à trier…',
    'Choose the folder your phone or camera fills, for example Camera Uploads. ShotTag groups its pictures into events and proposes an album folder for each, following your folder pattern. Nothing is moved before the last step.': "Choisissez le dossier que votre téléphone ou votre appareil remplit, par exemple Camera Uploads. ShotTag regroupe ses photos en évènements et propose un dossier d'album pour chacun, selon votre modèle de dossier. Rien n'est déplacé avant la dernière étape.",
    'Decision': 'Décision',
    'Delete': 'Supprimer',
    'Delete (D)': 'Supprimer (D)',
    'Every move can be undone from Journal and undo.': 'Chaque déplacement peut être annulé depuis Journal et annulation.',
    'Existing album': 'Album existant',
    "From your phone's or camera's folder to albums: ShotTag groups the pictures into events, proposes a folder for each following your pattern, and sets screenshots, memes and poor pictures aside.": "Du dossier de votre téléphone ou appareil vers des albums : ShotTag regroupe les photos en évènements, propose un dossier pour chacun selon votre modèle, et met de côté captures d'écran, mèmes et photos ratées.",
    'Goes into the existing album {folder}': "Va dans l'album existant {folder}",
    'Goes to': 'Va dans',
    'Improve metadata': 'Améliorer les métadonnées',
    'Include (I)': 'Inclure (I)',
    'Included': 'Inclus',
    'Keep': 'Garder',
    'Keep (K)': 'Garder (K)',
    'Leave out (L)': 'Laisser (L)',
    'Left out': 'Laissé',
    'Make this album': 'Créer cet album',
    'Memes': 'Mèmes',
    'Move': 'Déplacer',
    'Moved into albums': 'Déplacé dans des albums',
    'New album': 'Nouvel album',
    'New album folder: {folder}': "Nouveau dossier d'album : {folder}",
    'Next: improve the metadata of these albums  →': 'Suivant : améliorer les métadonnées de ces albums  →',
    'No album proposed yet: choose the folder to sort first.': "Aucun album proposé : choisissez d'abord le dossier à trier.",
    'Not restored: another file is now in its old place.': 'Non remis en place : un autre fichier occupe maintenant son ancien emplacement.',
    'Not restored: the file is no longer where ShotTag put it.': "Non remis en place : le fichier n'est plus là où ShotTag l'a mis.",
    'Nothing to suggest here.': 'Rien à suggérer ici.',
    'Pictures': 'Photos',
    'Quality': 'Qualité',
    'Recycle Bin': 'Corbeille',
    'Rename each album as you like. Pictures that probably belong to it but do not fit cleanly are listed below with the reason: I includes one, L leaves it where it is.': 'Renommez chaque album comme vous voulez. Les photos qui en font probablement partie sans y entrer clairement sont listées ci-dessous avec la raison : I en inclut une, L la laisse où elle est.',
    'Screenshots': "Captures d'écran",
    'Screenshots found in the folder. Kept ones go to your screenshots folder; deleted ones go to the Recycle Bin.': "Captures d'écran trouvées dans le dossier. Celles que vous gardez vont dans votre dossier de captures ; celles que vous supprimez vont à la Corbeille.",
    'Sent to the Recycle Bin': 'Envoyé à la Corbeille',
    'Set your pictures root in Settings first: albums are created there.': "Indiquez d'abord votre dossier des photos dans les Paramètres : c'est là que les albums sont créés.",
    'ShotTag shows every move first. Files are never overwritten, a move to another drive is checked by hash, deleted files go to the Recycle Bin, and every move can be undone from the journal.': "ShotTag montre d'abord chaque déplacement. Aucun fichier n'est écrasé, un déplacement vers un autre disque est vérifié par empreinte, les fichiers supprimés vont à la Corbeille, et chaque déplacement peut être annulé depuis le journal.",
    'Sort my pictures': 'Trier mes photos',
    'Source folder': 'Dossier à trier',
    'Start page': "Page d'accueil",
    'Taken hours apart from the rest of the trip.': 'Prise à des heures du reste du voyage.',
    'Taken on the way, far from where the trip happened.': "Prise en chemin, loin de l'endroit du voyage.",
    'Taken the same day the trip ends, after you left.': 'Prise le jour où le voyage se termine, après votre départ.',
    'Taken the same day the trip starts, before you got there.': 'Prise le jour où le voyage commence, avant votre arrivée.',
    'These files are in the Recycle Bin: put them back from there.': 'Ces fichiers sont dans la Corbeille : restaurez-les depuis celle-ci.',
    'To confirm': 'À confirmer',
    'What do you want to do?': 'Que voulez-vous faire ?',
    # --- 0.3 face review
    'Review a person:': 'Revoir une personne :',
    'Not this person (X)': 'Pas cette personne (X)',
    'named': 'nommé',
    # --- 0.3 suggestions
    'A screenshot: no camera, the size of a screen.': "Une capture d'écran : pas d'appareil photo, la taille d'un écran.",
    'A screenshot, by its name.': "Une capture d'écran, d'après son nom.",
    'Received or saved from an app: no camera data.': "Reçue ou enregistrée depuis une application : aucune donnée d'appareil photo.",
    'Blurred.': 'Floue.',
    'Too dark.': 'Trop sombre.',
    'Too bright.': 'Trop claire.',
    'A near-duplicate of a better shot taken just before or after.': "Un quasi-doublon d'une meilleure prise faite juste avant ou après.",
    # --- 0.3 keywords and search
    'Animals': 'Animaux',
    'Beach': 'Plage',
    'Beer': 'Bière',
    'Bicycle': 'Vélo',
    'Boat': 'Bateau',
    'Cat': 'Chat',
    'Computer': 'Ordinateur',
    'Concert': 'Concert',
    'Document': 'Document',
    'Dog': 'Chien',
    'Festival': 'Festival',
    'Flowers': 'Fleurs',
    'Food': 'Nourriture',
    'Looking at your pictures…': 'Lecture de vos photos…',
    'Mountains': 'Montagne',
    'No usable NVIDIA graphics card was found, so pictures are read on the processor, much more slowly.': "Aucune carte graphique NVIDIA utilisable n'a été trouvée : les photos sont lues par le processeur, bien plus lentement.",
    'Party': 'Fête',
    'Plane': 'Avion',
    'Sea': 'Mer',
    'Search': 'Recherche',
    'Search…': 'Rechercher…',
    'Seen in the picture, on this computer.': 'Vu dans la photo, sur cet ordinateur.',
    'Snow': 'Neige',
    'Sports event': 'Évènement sportif',
    'Sunset': 'Coucher de soleil',
    'Travel': 'Voyages',
    'Type in the box on the left: text seen in a picture (a number plate, a sign), a keyword, a person, a place, or words like “cat on a sofa”.': 'Tapez dans la case à gauche : un texte vu dans une photo (une plaque, un panneau), un mot-clé, une personne, un lieu, ou des mots comme « chat sur un canapé ».',
    'Wine': 'Vin',
    # --- 0.3 people as a reason
    'Taken the same day, with people of this album: {people}.': 'Prise le même jour, avec des personnes de cet album : {people}.',
    'People of this album are on it too: {people}.': 'Des personnes de cet album y figurent aussi : {people}.',
    # --- 0.3 memes and no value
    'A label or packaging.': 'Une étiquette ou un emballage.',
    'A meme: text over a picture, or a picture made to be shared.': 'Un mème : du texte sur une image, ou une image faite pour être partagée.',
    'A parking space or ticket.': 'Une place ou un ticket de parking.',
    'A receipt or a document.': 'Un ticket de caisse ou un document.',
    'Almost no detail: probably a finger over the lens or a shot taken by accident.': "Presque aucun détail : sans doute un doigt sur l'objectif ou une photo prise par erreur.",
    'An almost uniform picture: probably taken by accident.': 'Une image presque uniforme : sans doute prise par erreur.',
    'Blurred or badly exposed pictures, and near-duplicates of a better shot. Suggestions only: nothing is deleted unless you say so.': "Photos floues ou mal exposées, et quasi-doublons d'une meilleure prise. Ce ne sont que des suggestions : rien n'est supprimé sans votre accord.",
    'Looks like a shot taken by accident.': 'Semble prise par erreur.',
    'Memes: text over a picture, or pictures made to be shared. Kept ones go to your memes folder; deleted ones go to the Recycle Bin.': 'Mèmes : du texte sur une image, ou des images faites pour être partagées. Ceux que vous gardez vont dans votre dossier de mèmes ; ceux que vous supprimez vont à la Corbeille.',
    'No value': 'Sans intérêt',
    'Pictures received or saved from apps that are not memes. Kept ones stay where they are; deleted ones go to the Recycle Bin.': 'Images reçues ou enregistrées depuis des applications, qui ne sont pas des mèmes. Celles que vous gardez restent où elles sont ; celles que vous supprimez vont à la Corbeille.',
    'Pictures that do not seem worth keeping: receipts, documents, labels, parking spaces, and shots taken by accident. Suggestions only: nothing is deleted unless you say so.': "Photos qui ne semblent pas valoir la peine d'être gardées : tickets, documents, étiquettes, places de parking et photos prises par erreur. Ce ne sont que des suggestions : rien n'est supprimé sans votre accord.",
    'Received': 'Reçues',
    'Cover': 'Couverture',
    'Favourite': 'Favori',
    'Wallpaper': "Fond d'écran",
    'Print': 'À imprimer',
    'Share': 'À partager',
    'Private': 'Privé',
    'Pictures ({n})': 'Photos ({n})',
    'To confirm ({n})': 'À confirmer ({n})',
    'Proposed as the cover by the image model on this computer. C on another picture changes it.': "Proposée comme couverture par le modèle d'images de cet ordinateur. C sur une autre photo la change.",
    'Select pictures (Ctrl or Shift for several), then mark them: Cover (one per album), Favourite, Wallpaper, Print, Share or Private. The same key again takes the mark away. Marks are written into the files when the album is made.': "Sélectionnez des photos (Ctrl ou Maj pour plusieurs), puis marquez-les : Couverture (une par album), Favori, Fond d'écran, À imprimer, À partager ou Privé. La même touche retire la marque. Les marques sont écrites dans les fichiers quand l'album est créé.",
    'Loading the face model…': 'Chargement du modèle de visages…',
    'Loading the image model…': "Chargement du modèle d'images…",
    'Looking for dates and places…': 'Recherche des dates et des lieux…',
    'No date to propose. Every file has a date that fits its folder\'s name, or no folder name gives a date ("2024-11-05 au 07 - Porto", "Été 2015"...).': 'Aucune date à proposer. Chaque fichier a une date qui correspond au nom de son dossier, ou aucun nom de dossier ne donne de date (« 2024-11-05 au 07 - Porto », « Été 2015 »…).',
    'No one to propose yet. Find the faces with the button above, then name a few: ShotTag proposes those people in your other photos.': "Personne à proposer pour l'instant. Trouvez les visages avec le bouton ci-dessus, puis nommez-en quelques-uns : ShotTag propose ces personnes dans vos autres photos.",
    "No place to propose. Every file has a position and a place name, or nothing nearby in time, in a camera's GPS track or in a folder name gives one. Photos still without a position can be sent to the AI with the button above.": "Aucun lieu à proposer. Chaque fichier a une position et un nom de lieu, ou rien ne permet d'en trouver un (une photo proche dans le temps, la trace GPS d'une caméra, un nom de dossier). Les photos encore sans position peuvent être envoyées à l'IA avec le bouton ci-dessus.",
    # --- Photo scores
    "All albums": "Tous les albums",
    "Comparing the best photos…": "Comparaison des meilleures photos…",
    "Estimated cost: about {usd} US dollars, {most} if every answer were as long as allowed.": "Coût estimé : environ {usd} dollars US, {most} si chaque réponse était aussi longue que permis.",
    "Google Gemini": "Google Gemini",
    "Photos of people go to {ai} with their faces visible: the score needs them. Each photo is sent at most {side} pixels wide, without its metadata, its file name or anyone's name. The face recognition data stays on this computer.": "Les photos de personnes partent chez {ai} avec les visages visibles : la note en a besoin. Chaque photo est envoyée en {side} pixels au plus, sans ses métadonnées, sans son nom de fichier ni le nom de personne. Les données de reconnaissance des visages restent sur cet ordinateur.",
    "Scored by {by}.": "Notée par {by}.",
    "Scored by {by}. Place {top} in the album's top, by score.": "Notée par {by}. Place {top} dans le top de l'album, d'après la note.",
    "Scored by {by}. Place {top} in the album's top: {top_by} compared the best photos side by side.": "Notée par {by}. Place {top} dans le top de l'album : {top_by} a comparé les meilleures photos côte à côte.",
    "The comparison failed, so the top follows the scores: {error}": "La comparaison a échoué, le top suit donc les notes : {error}",
    "Then {model} compares each album's best photos ({n} in all) and sets its top.": "Ensuite, {model} compare les meilleures photos de chaque album ({n} au total) et fixe son top.",
    "This computer: free, nothing is sent": "Cet ordinateur : gratuit, rien n'est envoyé",
    "Top {n}": "Top {n}",
    "composition": "composition",
    "emotion": "émotion",
    "people": "personnes",
    "technique": "technique",
    "top {n}": "top {n}",
    # --- The Photos page, the menu and the look
    'AI for keywords and scores':
        'IA pour les mots-clés et les notes',
    'Add a keyword':
        'Ajouter un mot-clé',
    'All':
        'Toutes',
    'Already in the file: {words}':
        'Déjà dans le fichier : {words}',
    'Analyse the photos…':
        'Analyser les photos…',
    'Anthropic Claude: Haiku looks, Sonnet picks the top':
        'Anthropic Claude : Haiku analyse, Sonnet choisit le top',
    'Appearance':
        'Apparence',
    'Approve all':
        'Tout valider',
    'Approve and next (Enter)':
        'Valider et suivante (Entrée)',
    'Approve the {n} photos (Enter)':
        'Valider les {n} photos (Entrée)',
    'Auto':
        'Auto',
    'Auto follows Windows.':
        'Auto suit Windows.',
    'Click to leave this keyword out, click again to keep it.':
        'Cliquez pour écarter ce mot-clé, recliquez pour le garder.',
    'Complete':
        'Compléter',
    'Composition':
        'Composition',
    'Ctrl or Shift chooses several photos: a mark or a yes then counts for all of them.':
        'Ctrl ou Maj choisit plusieurs photos : une marque ou une validation compte alors pour toutes.',
    'Dark':
        'Sombre',
    'Emotion':
        'Émotion',
    'Every photo here is already done. Nothing was sent.':
        "Toutes ces photos sont déjà analysées. Rien n'a été envoyé.",
    'Journal':
        'Journal',
    'Keywords, scores, favourites, dates, places and people, written into the files of a folder you choose after you check them.':
        "Mots-clés, notes, favoris, dates, lieux et personnes, écrits dans les fichiers d'un dossier que vous choisissez, après votre vérification.",
    'Light':
        'Clair',
    'Looking at your photos…':
        'Analyse de vos photos…',
    'Mark as':
        'Marquer comme',
    'Mark as (dashed: suggested)':
        'Marquer comme (pointillé : suggéré)',
    'My photos':
        'Mes photos',
    'No photo here yet. Choose a folder first.':
        "Pas encore de photo ici. Choisissez d'abord un dossier.",
    'No score yet. Press Analyse the photos: the best ones then show here.':
        "Pas encore de note. Appuyez sur Analyser les photos : les meilleures s'affichent alors ici.",
    'Nothing left to review here.':
        'Plus rien à vérifier ici.',
    'Organise':
        'Ranger',
    'Pick a folder. ShotTag reads it and every folder inside it, photos first, and proposes dates, places and people. The Photos page adds keywords, scores and marks. Nothing is changed yet.':
        "Choisissez un dossier. ShotTag le lit avec tous ses sous-dossiers, les photos d'abord, et propose dates, lieux et personnes. La page Photos ajoute mots-clés, notes et marques. Rien n'est encore modifié.",
    'Prices checked on {date}. Keys are kept in Windows Credential Manager. Before a photo leaves this computer to find a place, every face on it is covered. Photos sent for keywords and a score keep their faces visible.':
        "Prix vérifiés le {date}. Les clés sont gardées dans le Gestionnaire d'identification de Windows. Avant qu'une photo quitte cet ordinateur pour trouver un lieu, chaque visage y est masqué. Les photos envoyées pour les mots-clés et la note gardent leurs visages visibles.",
    'Read the pictures of this folder for the search':
        'Lire les photos de ce dossier pour la recherche',
    'Skip':
        'Passer',
    'Sort into albums':
        'Trier en albums',
    'Suggested':
        'Suggéré',
    'Suggested keywords':
        'Mots-clés proposés',
    'Technique':
        'Technique',
    'What is on each picture and the text inside it, read on this computer only.':
        "Ce qu'on voit sur chaque photo et le texte qu'elle contient, lus sur cet ordinateur seulement.",
    'Write…':
        'Écrire…',
    'nobody, not counted':
        'personne, non compté',
    'Best': 'Meilleure',
    'Blurred, dark, accidental or very low-scored photos. A photo you marked, as Favourite for instance, never shows here.': "Photos floues, sombres, prises par accident ou très mal notées. Une photo que vous avez marquée, comme Favori par exemple, n'apparaît jamais ici.",
    'Buy me a coffee': 'Offrez-moi un café',
    'Comparing photos taken moments apart…': 'Comparaison des photos prises à quelques instants…',
    'Del': 'Suppr',
    'Delete…': 'Supprimer…',
    'Do them again': 'Les refaire',
    'Documents': 'Documents',
    'Estimated from the file numbers: {files}.': "Estimée d'après les numéros de fichiers : {files}.",
    'Folders where nearly everything is worth deleting': 'Dossiers où presque tout est à supprimer',
    'Like {app}? You can support it with a coffee on Ko-fi.': 'Vous aimez {app} ? Vous pouvez le soutenir avec un café sur Ko-fi.',
    'Memes, forwarded pictures and greeting cards.': 'Mèmes, images transférées et cartes de vœux.',
    'Moving to the Recycle Bin…': 'Envoi à la Corbeille…',
    'Near-duplicates': 'Quasi-doublons',
    'Not one of these: take it out': 'Pas à sa place ici : retirer de la liste',
    'Nothing here.': 'Rien ici.',
    'Open in your browser': 'Ouvrir dans votre navigateur',
    'Open its folder': 'Ouvrir son dossier',
    'Pictures of a phone or computer screen.': "Images d'un écran de téléphone ou d'ordinateur.",
    'Receipts, tickets, labels, menus, signs: photographed to remember what they say.': "Tickets de caisse, billets, étiquettes, menus, panneaux : photographiés pour retenir ce qu'ils disent.",
    'Select all': 'Tout sélectionner',
    'Select all but the best': 'Tout sélectionner sauf la meilleure',
    'Selects the photos of {folder}': 'Sélectionne les photos de {folder}',
    'Shots of the same scene taken moments apart. The best of each group comes first.': 'Prises de la même scène à quelques instants. La meilleure de chaque groupe vient en premier.',
    'Skip them': 'Les passer',
    'Skipping saves about {usd} US dollars.': 'Les passer économise environ {usd} dollars US.',
    'Some were done before the sections existed (worth deleting, memes, screenshots, documents): doing them again sorts them too.': "Certaines ont été analysées avant l'arrivée des sections (à supprimer, mèmes, captures d'écran, documents) : les refaire les trie aussi.",
    'The AI scored them before these sections existed. You see the cost first.': "L'IA les a notées avant l'arrivée de ces sections. Vous voyez d'abord le coût.",
    "The camera's clock was wrong. Its files move together, so their order and the time between them stay.": "L'horloge de l'appareil était fausse. Ses fichiers sont décalés ensemble : leur ordre et le temps entre eux restent.",
    'The video clock is {shift} off from the photos. The file numbers show it: {files}.': "L'horloge des vidéos a {shift} d'écart avec les photos. Les numéros de fichiers le montrent : {files}.",
    'Worth deleting': 'À supprimer',
    'Writing stopped: {error}': "L'écriture s'est arrêtée : {error}",
    'Skipped: the file was deleted or moved meanwhile.': 'Passé : le fichier a été supprimé ou déplacé entre-temps.',
}


PLURALS = {
    'Send {n} photo to {ai} ({model})?': ('Envoyer {n} photo à {ai} ({model}) ?', 'Envoyer {n} photos à {ai} ({model}) ?'),
    "{n} photo": ("{n} photo", "{n} photos"),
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
    '{n} file not written: see the red State.': ("{n} fichier non écrit : voir l'État en rouge.", "{n} fichiers non écrits : voir l'État en rouge."),
    '{n} album folder found, {m} read with this pattern.': ("{n} dossier d'album trouvé, {m} lu avec ce modèle.", "{n} dossiers d'album trouvés, {m} lus avec ce modèle."),
    '{n} album': ('{n} album', '{n} albums'),
    '{n} album proposed.': ('{n} album proposé.', '{n} albums proposés.'),
    '{n} decision still open.': ('{n} décision encore ouverte.', '{n} décisions encore ouvertes.'),
    '{n} file could not be moved and stayed where it was.': ("{n} fichier n'a pas pu être déplacé et est resté à sa place.", "{n} fichiers n'ont pas pu être déplacés et sont restés à leur place."),
    '{n} file is already in its album and stays where it is.': ('{n} fichier est déjà dans son album et reste où il est.', '{n} fichiers sont déjà dans leur album et restent où ils sont.'),
    '{n} file is on a drive with no Recycle Bin: ShotTag leaves it where it is.': ('{n} fichier est sur un disque sans Corbeille : ShotTag le laisse où il est.', '{n} fichiers sont sur un disque sans Corbeille : ShotTag les laisse où ils sont.'),
    '{n} file moved.': ('{n} fichier déplacé.', '{n} fichiers déplacés.'),
    '{n} file will be moved.': ('{n} fichier sera déplacé.', '{n} fichiers seront déplacés.'),
    '{n} file will go to the Recycle Bin.': ('{n} fichier ira à la Corbeille.', '{n} fichiers iront à la Corbeille.'),
    '{n} file will go to the Recycle Bin. You can put it back from there.': ('{n} fichier ira à la Corbeille. Vous pourrez le restaurer depuis celle-ci.', '{n} fichiers iront à la Corbeille. Vous pourrez les restaurer depuis celle-ci.'),
    '{n} picture': ('{n} photo', '{n} photos'),
    '{n} picture to confirm': ('{n} photo à confirmer', '{n} photos à confirmer'),
    '{n} picture to move.': ('{n} photo à déplacer.', '{n} photos à déplacer.'),
    '{n} to confirm': ('{n} à confirmer', '{n} à confirmer'),
    '{n} picture for “{q}”. Double-click one to see it in its folder.': ('{n} photo pour « {q} ». Double-cliquez sur une photo pour la voir dans son dossier.', '{n} photos pour « {q} ». Double-cliquez sur une photo pour la voir dans son dossier.'),
    'Send {n} photo to {ai} ({model}) for keywords, a score and suggested marks?':
        ('Envoyer {n} photo à {ai} ({model}) pour des mots-clés, une note et des marques suggérées ?', 'Envoyer {n} photos à {ai} ({model}) pour des mots-clés, une note et des marques suggérées ?'),
    'Write {n} file…':
        ('Écrire {n} fichier…', 'Écrire {n} fichiers…'),
    '{n} photo already done: not sent again.':
        ('{n} photo déjà analysée : elle ne sera pas renvoyée.', '{n} photos déjà analysées : elles ne seront pas renvoyées.'),
    '{n} photo could not be done: {error}':
        ("{n} photo n'a pas pu être analysée : {error}", "{n} photos n'ont pas pu être analysées : {error}"),
    '{n} photo done.':
        ('{n} photo analysée.', '{n} photos analysées.'),
    'Stopped: {n} file is still to write.':
        ('Arrêté : {n} fichier reste à écrire.', 'Arrêté : {n} fichiers restent à écrire.'),
    '{n} file was deleted or moved meanwhile: skipped.':
        ('{n} fichier a été supprimé ou déplacé entre-temps : passé.', '{n} fichiers ont été supprimés ou déplacés entre-temps : passés.'),
    'Sort {n} photo done before…':
        ('Trier {n} photo déjà analysée…', 'Trier {n} photos déjà analysées…'),
    'Delete {n} photo…':
        ('Supprimer {n} photo…', 'Supprimer {n} photos…'),
    '{n} photo here was already done by the AI.':
        ("{n} photo ici a déjà été analysée par l'IA.", "{n} photos ici ont déjà été analysées par l'IA."),
    '{n} file could not be deleted.':
        ("{n} fichier n'a pas pu être supprimé.", "{n} fichiers n'ont pas pu être supprimés."),
    '{n} file in the Recycle Bin.':
        ('{n} fichier dans la Corbeille.', '{n} fichiers dans la Corbeille.'),
}
