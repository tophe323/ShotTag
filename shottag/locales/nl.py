"""Nederlands."""

MESSAGES = {
    # --- Window, pages, buttons
    "Choose folder…": "Map kiezen…",
    "Choose the folder with your photos and videos": "Kies de map met je foto's en video's",
    "No folder chosen": "Geen map gekozen",
    "Reading your photos and videos…": "Je foto's en video's worden gelezen…",
    "Stop": "Stoppen",
    "Dates": "Datums",
    "Places": "Plaatsen",
    "People": "Personen",
    "Journal and undo": "Logboek en ongedaan maken",
    "File": "Bestand",
    "Now": "Nu",
    "Proposed": "Voorstel",
    "Why": "Waarom",
    "State": "Status",
    "To review": "Na te kijken",
    "Accepted": "Aanvaard",
    "Rejected": "Geweigerd",
    "Written": "Geschreven",
    "Failed": "Mislukt",
    "Ready": "Klaar",
    "Accept (A)": "Aanvaarden (A)",
    "Reject (R)": "Weigeren (R)",
    "Accept the whole group (Shift+A)": "Hele groep aanvaarden (Shift+A)",
    "Reject the whole group (Shift+R)": "Hele groep weigeren (Shift+R)",
    "Next group (N)": "Volgende groep (N)",
    "Choose a group on the left. A accepts, R rejects, Shift+A accepts the whole group, "
    "N goes to the next group. Nothing is written until you press Write.":
        "Kies links een groep. A aanvaardt, R weigert, Shift+A aanvaardt de hele groep, "
        "N gaat naar de volgende groep. Er wordt niets geschreven tot je op Schrijven drukt.",
    "Beside each file, in a .xmp sidecar (the original is not touched)":
        "Naast elk bestand, in een .xmp-bestand (het origineel blijft onaangeroerd)",
    'In the file itself': 'In het bestand zelf',
    "Check before writing": "Nakijken voor het schrijven",
    "Writing…": "Schrijven…",
    # --- Journal
    "Every write is listed here with the old values. Undo puts the files of a batch back "
    "exactly as they were, checked by hash.":
        "Elke schrijfactie staat hier met de oude waarden. Ongedaan maken zet de bestanden van een reeks "
        "precies terug zoals ze waren, gecontroleerd met een hash.",
    "Undo this batch": "Deze reeks ongedaan maken",
    "Undo": "Ongedaan maken",
    "Batch": "Reeks",
    "When": "Wanneer",
    "Where": "Waar",
    "Files written": "Geschreven bestanden",
    "Undone": "Ongedaan gemaakt op",
    "Put back every file of batch {n} as it was before?": "Elk bestand van reeks {n} terugzetten zoals het was?",
    # --- Why a value is proposed
    "The file has no date.": "Het bestand heeft geen datum.",
    "The camera's clock was never set ({old}).": "De klok van het toestel werd nooit ingesteld ({old}).",
    "Day changes from {old_day} to {new_day}, to fit the folder “{folder}”.": "De dag verandert van {old_day} naar {new_day}, om bij de map “{folder}” te passen.",
    "No date in the file. Its name gives one.": "Geen datum in het bestand. De naam geeft er een.",
    "The file says {old_day}. Its name says {new_day}, which fits the folder “{folder}”.":
        "Het bestand zegt {old_day}. De naam zegt {new_day}, en dat past bij de map “{folder}”.",
    'Recognised from the scenery by {ai}: {place}.': 'Herkend aan het landschap door {ai}: {place}.',
    "From Google Takeout ({file}).": 'Uit Google Takeout ({file}).',
    "Face matches {name} ({score} %).": "Gezicht herkend: {name} ({score} %).",
    # --- Results of a write
    "Written in the file.": "In het bestand geschreven.",
    "Written in the sidecar {name}.": "Geschreven in het bijbestand {name}.",
    "Not possible: a {ext} file cannot store this. Nothing was written.":
        "Niet mogelijk: een {ext}-bestand kan dit niet bevatten. Er werd niets geschreven.",
    "Failed, file restored: {error}": "Mislukt, bestand teruggezet: {error}",
    "Failed and the file could NOT be restored: {error}": "Mislukt en het bestand kon NIET teruggezet worden: {error}",
    "Read back different from what was written: {problems}": "Teruggelezen waarde verschilt van wat geschreven werd: {problems}",
    "Restored.": "Teruggezet.",
    "Not restored: the file changed after ShotTag wrote it.":
        "Niet teruggezet: het bestand is veranderd nadat ShotTag het schreef.",
    "Not restored: its backup is missing or damaged.": "Niet teruggezet: de reservekopie ontbreekt of is beschadigd.",
    "Not restored: the restored file does not match the original's hash.":
        "Niet teruggezet: het teruggezette bestand komt niet overeen met de hash van het origineel.",
    # --- People
    'Find faces': 'Gezichten zoeken',
    'Name of the person chosen above, then Enter': 'Naam van de persoon hierboven gekozen, dan Enter',
    'Name': 'Benoemen',
    'Faces not named yet, most frequent first. They never leave this computer.': 'Gezichten zonder naam, de vaakst voorkomende eerst. Ze verlaten deze computer nooit.',
    'Faces are read on the graphics card (CUDA), on this computer only.': 'Gezichten worden gelezen door de grafische kaart (CUDA), alleen op deze computer.',
    'No usable NVIDIA graphics card was found, so faces are read on the processor, much more slowly.': 'Er werd geen bruikbare NVIDIA-grafische kaart gevonden, dus gezichten worden door de processor gelezen, veel trager.',
    'Looking for faces…': 'Gezichten zoeken…',
    'From the folder name “{text}”: {place}.': 'Uit de mapnaam ‘{text}’: {place}.',
    'From the folder name “{text}”: {place}. Also named: {others}.': 'Uit de mapnaam ‘{text}’: {place}. Ook genoemd: {others}.',
    'Taken {minutes} min from {file}, which has a position.': 'Genomen {minutes} min na of voor {file}, dat een positie heeft.',
    # --- Places and AI
    'Add your {ai} key in Settings first.': 'Voeg eerst je {ai}-sleutel toe bij Instellingen.',
    '{model}: ${inp} in, ${out} out per million tokens': '{model}: {inp} $ invoer, {out} $ uitvoer per miljoen tokens',
    'Estimated cost: at most {usd} US dollars.': 'Geschatte kost: hoogstens {usd} Amerikaanse dollar.',
    'AI for places': 'AI voor plaatsen',
    'Asking {ai}…': '{ai} wordt gevraagd…',
    'Each photo is sent small, without its metadata, with every face covered by a grey box.': 'Elke foto wordt klein verstuurd, zonder metadata, met elk gezicht bedekt door een grijs vak.',
    'Ask {ai} where the photos without a place were taken…': "{ai} vragen waar de foto's zonder plaats genomen zijn…",
    '{ai} key': '{ai}-sleutel',
    'Settings': 'Instellingen',
    '{ai} model': '{ai}-model',
    'Every photo has a place or a proposal.': 'Elke foto heeft een plaats of een voorstel.',
    "From the camera's own GPS track, copied where other programs read it.": "Uit het eigen GPS-spoor van de camera, gekopieerd naar waar andere programma's het lezen.",
    # --- ClipShrink layout: steps, welcome, settings page
    'Find photos': "Foto's zoeken",
    'Find your photos and videos': "Zoek uw foto's en video's",
    'Folder': 'Map',
    'Language': 'Taal',
    'Next: {page}  →': 'Volgende: {page}  →',
    'Photos': "Foto's",
    'Save': 'Opslaan',
    'Videos': "Video's",
    'Welcome to {app}': 'Welkom bij {app}',
    'Where to write': 'Waar schrijven',
    # --- Keywords and place text
    'Looked up offline from the position in the file.': 'Offline opgezocht aan de hand van de positie in het bestand.',
    'Already in the file. Nothing was written.': 'Staat al in het bestand. Er is niets geschreven.',
    # --- Picture check and journal copy
    '(from the journal copy beside the photos)': "(uit de kopie van het logboek naast de foto's)",
    'The journal copy beside the photos could not be saved: {error}': "De kopie van het logboek naast de foto's kon niet worden opgeslagen: {error}",
    'the picture could not be checked in this type of file, so the original was left as it was': 'het beeld kon in dit soort bestand niet worden gecontroleerd, dus het origineel is gelaten zoals het was',
    'the picture or video data would have changed, so the original was left as it was': 'het beeld of de video zou veranderd zijn, dus het origineel is gelaten zoals het was',
    # --- 0.3 library layout and data folder
    '(synced by {service})': '(gesynchroniseerd door {service})',
    'Album folder': 'Albummap',
    'Choose a folder': 'Kies een map',
    'Choose…': 'Kiezen…',
    'Data folder': 'Gegevensmap',
    'Detect from my folders': 'Herkennen uit mijn mappen',
    'Event name': 'Naam van het evenement',
    'I accept that {service} keeps a copy of this data': 'Ik aanvaard dat {service} een kopie van deze gegevens bewaart',
    'Into the next month': 'Over twee maanden',
    'Into the next year': 'Over twee jaren',
    'Memes folder': 'Map voor memes',
    'Move…': 'Verplaatsen…',
    'One day': 'Eén dag',
    'Pictures root': 'Fotomap',
    'Same month': 'Zelfde maand',
    'Screenshots folder': 'Map voor schermafbeeldingen',
    "ShotTag keeps face fingerprints, people's names, the journal of every change and its indexes in this folder. It holds no photos.": "ShotTag bewaart in deze map de vingerafdrukken van gezichten, de namen van personen, het logboek van elke wijziging en de indexen. Er staan geen foto's in.",
    "This folder is synced by {service}: your face fingerprints and people's names would be copied to its servers.": 'Deze map wordt gesynchroniseerd door {service}: de vingerafdrukken van gezichten en de namen van personen zouden naar zijn servers gekopieerd worden.',
    'Use this folder': 'Deze map gebruiken',
    'Variables: {YYYY} {MM} {DD} for the first day, {YYYY2} {MM2} {DD2} for the last day, {range} for the dates and {name} for the event. Everything else is your own text.': 'Variabelen: {YYYY} {MM} {DD} voor de eerste dag, {YYYY2} {MM2} {DD2} voor de laatste, {range} voor de datums en {name} voor het evenement. Al de rest is uw eigen tekst.',
    # --- 0.3 sorting
    'Album': 'Album',
    'Albums': 'Albums',
    'Check before moving': 'Controleren voor het verplaatsen',
    'Check before moving…': 'Controleren voor het verplaatsen…',
    'Choose the folder to sort': 'Kies de map om te sorteren',
    'Choose the folder to sort first.': 'Kies eerst de map om te sorteren.',
    'Choose the folder to sort…': 'Map om te sorteren kiezen…',
    'Choose the folder your phone or camera fills, for example Camera Uploads. ShotTag groups its pictures into events and proposes an album folder for each, following your folder pattern. Nothing is moved before the last step.': "Kies de map die uw telefoon of camera vult, bijvoorbeeld Camera Uploads. ShotTag groepeert de foto's in evenementen en stelt voor elk een albummap voor volgens uw mappatroon. Niets wordt verplaatst voor de laatste stap.",
    'Decision': 'Beslissing',
    'Delete': 'Verwijderen',
    'Delete (D)': 'Verwijderen (D)',
    'Every move can be undone from Journal and undo.': 'Elke verplaatsing kan ongedaan gemaakt worden vanuit Logboek en ongedaan maken.',
    'Existing album': 'Bestaand album',
    "From your phone's or camera's folder to albums: ShotTag groups the pictures into events, proposes a folder for each following your pattern, and sets screenshots, memes and poor pictures aside.": "Van de map van uw telefoon of camera naar albums: ShotTag groepeert de foto's in evenementen, stelt voor elk een map voor volgens uw patroon, en zet schermafbeeldingen, memes en mislukte foto's apart.",
    'Goes into the existing album {folder}': 'Gaat in het bestaande album {folder}',
    'Goes to': 'Gaat naar',
    'Improve metadata': 'Metadata verbeteren',
    'Include (I)': 'Opnemen (I)',
    'Included': 'Opgenomen',
    'Keep': 'Bewaren',
    'Keep (K)': 'Bewaren (K)',
    'Leave out (L)': 'Weglaten (L)',
    'Left out': 'Weggelaten',
    'Make this album': 'Dit album maken',
    'Memes': 'Memes',
    'Move': 'Verplaatsen',
    'Moved into albums': 'Naar albums verplaatst',
    'New album': 'Nieuw album',
    'New album folder: {folder}': 'Nieuwe albummap: {folder}',
    'Next: improve the metadata of these albums  →': 'Volgende: de metadata van deze albums verbeteren  →',
    'No album proposed yet: choose the folder to sort first.': 'Nog geen album voorgesteld: kies eerst de map om te sorteren.',
    'Not restored: another file is now in its old place.': 'Niet teruggezet: er staat nu een ander bestand op zijn oude plaats.',
    'Not restored: the file is no longer where ShotTag put it.': 'Niet teruggezet: het bestand staat niet meer waar ShotTag het zette.',
    'Nothing to suggest here.': 'Hier niets voor te stellen.',
    'Pictures': "Foto's",
    'Quality': 'Kwaliteit',
    'Recycle Bin': 'Prullenbak',
    'Rename each album as you like. Pictures that probably belong to it but do not fit cleanly are listed below with the reason: I includes one, L leaves it where it is.': "Geef elk album de naam die u wilt. Foto's die er waarschijnlijk bij horen maar niet helemaal passen staan hieronder met de reden: I neemt er een op, L laat ze staan.",
    'Screenshots': 'Schermafbeeldingen',
    'Screenshots found in the folder. Kept ones go to your screenshots folder; deleted ones go to the Recycle Bin.': 'Schermafbeeldingen in de map. Wat u bewaart gaat naar uw map voor schermafbeeldingen; wat u verwijdert gaat naar de Prullenbak.',
    'Sent to the Recycle Bin': 'Naar de Prullenbak gestuurd',
    'Set your pictures root in Settings first: albums are created there.': 'Stel eerst uw fotomap in bij Instellingen: daar worden de albums gemaakt.',
    'ShotTag shows every move first. Files are never overwritten, a move to another drive is checked by hash, deleted files go to the Recycle Bin, and every move can be undone from the journal.': 'ShotTag toont eerst elke verplaatsing. Geen bestand wordt overschreven, een verplaatsing naar een andere schijf wordt gecontroleerd met een hash, verwijderde bestanden gaan naar de Prullenbak, en elke verplaatsing kan ongedaan gemaakt worden vanuit het logboek.',
    'Sort my pictures': "Mijn foto's sorteren",
    'Source folder': 'Map om te sorteren',
    'Start page': 'Startpagina',
    'Taken hours apart from the rest of the trip.': 'Uren los van de rest van de reis genomen.',
    'Taken on the way, far from where the trip happened.': 'Onderweg genomen, ver van waar de reis plaatsvond.',
    'Taken the same day the trip ends, after you left.': 'Genomen op de dag dat de reis eindigt, na uw vertrek.',
    'Taken the same day the trip starts, before you got there.': 'Genomen op de dag dat de reis begint, voor uw aankomst.',
    'These files are in the Recycle Bin: put them back from there.': 'Deze bestanden staan in de Prullenbak: zet ze daar terug.',
    'To confirm': 'Te bevestigen',
    'What do you want to do?': 'Wat wilt u doen?',
    # --- 0.3 face review
    'Review a person:': 'Een persoon nakijken:',
    'Not this person (X)': 'Niet deze persoon (X)',
    'named': 'benoemd',
    # --- 0.3 suggestions
    'A screenshot: no camera, the size of a screen.': 'Een schermafbeelding: geen camera, de grootte van een scherm.',
    'A screenshot, by its name.': 'Een schermafbeelding, volgens de naam.',
    'Received or saved from an app: no camera data.': 'Ontvangen of bewaard vanuit een app: geen cameragegevens.',
    'Blurred.': 'Onscherp.',
    'Too dark.': 'Te donker.',
    'Too bright.': 'Te licht.',
    'A near-duplicate of a better shot taken just before or after.': 'Een bijna-dubbel van een betere opname net ervoor of erna.',
    # --- 0.3 keywords and search
    'Animals': 'Dieren',
    'Beach': 'Strand',
    'Beer': 'Bier',
    'Bicycle': 'Fiets',
    'Boat': 'Boot',
    'Cat': 'Kat',
    'Computer': 'Computer',
    'Concert': 'Concert',
    'Document': 'Document',
    'Dog': 'Hond',
    'Festival': 'Festival',
    'Flowers': 'Bloemen',
    'Food': 'Eten',
    'Looking at your pictures…': "Uw foto's worden bekeken…",
    'Mountains': 'Bergen',
    'No usable NVIDIA graphics card was found, so pictures are read on the processor, much more slowly.': "Geen bruikbare NVIDIA-videokaart gevonden: de foto's worden door de processor gelezen, veel trager.",
    'Party': 'Feest',
    'Plane': 'Vliegtuig',
    'Sea': 'Zee',
    'Search': 'Zoeken',
    'Search…': 'Zoeken…',
    'Seen in the picture, on this computer.': 'Gezien in de foto, op deze computer.',
    'Snow': 'Sneeuw',
    'Sports event': 'Sportevenement',
    'Sunset': 'Zonsondergang',
    'Travel': 'Reizen',
    'Type in the box on the left: text seen in a picture (a number plate, a sign), a keyword, a person, a place, or words like “cat on a sofa”.': 'Typ in het vak links: tekst in een foto (een nummerplaat, een bord), een trefwoord, een persoon, een plaats, of woorden zoals ‘kat op een bank’.',
    'Wine': 'Wijn',
    # --- 0.3 people as a reason
    'Taken the same day, with people of this album: {people}.': 'Dezelfde dag genomen, met personen uit dit album: {people}.',
    'People of this album are on it too: {people}.': 'Er staan ook personen uit dit album op: {people}.',
    # --- 0.3 memes and no value
    'A label or packaging.': 'Een etiket of verpakking.',
    'A meme: text over a picture, or a picture made to be shared.': 'Een meme: tekst op een afbeelding, of een afbeelding gemaakt om te delen.',
    'A parking space or ticket.': 'Een parkeerplaats of parkeerticket.',
    'A receipt or a document.': 'Een kassabon of een document.',
    'Almost no detail: probably a finger over the lens or a shot taken by accident.': 'Bijna geen detail: waarschijnlijk een vinger voor de lens of een foto per ongeluk.',
    'An almost uniform picture: probably taken by accident.': 'Een bijna egale afbeelding: waarschijnlijk per ongeluk genomen.',
    'Blurred or badly exposed pictures, and near-duplicates of a better shot. Suggestions only: nothing is deleted unless you say so.': "Onscherpe of slecht belichte foto's, en bijna-dubbels van een betere opname. Alleen voorstellen: niets wordt verwijderd zonder uw akkoord.",
    'Looks like a shot taken by accident.': 'Lijkt per ongeluk genomen.',
    'Memes: text over a picture, or pictures made to be shared. Kept ones go to your memes folder; deleted ones go to the Recycle Bin.': 'Memes: tekst op een afbeelding, of afbeeldingen gemaakt om te delen. Wat u bewaart gaat naar uw map voor memes; wat u verwijdert gaat naar de Prullenbak.',
    'No value': 'Zonder waarde',
    'Pictures received or saved from apps that are not memes. Kept ones stay where they are; deleted ones go to the Recycle Bin.': 'Afbeeldingen ontvangen of bewaard vanuit apps die geen memes zijn. Wat u bewaart blijft staan; wat u verwijdert gaat naar de Prullenbak.',
    'Pictures that do not seem worth keeping: receipts, documents, labels, parking spaces, and shots taken by accident. Suggestions only: nothing is deleted unless you say so.': "Foto's die het bewaren niet waard lijken: kassabonnen, documenten, etiketten, parkeerplaatsen en foto's per ongeluk. Alleen voorstellen: niets wordt verwijderd zonder uw akkoord.",
    'Received': 'Ontvangen',
    'Cover': 'Omslag',
    'Favourite': 'Favoriet',
    'Wallpaper': 'Achtergrond',
    'Print': 'Afdrukken',
    'Share': 'Delen',
    'Private': 'Privé',
    'Pictures ({n})': "Foto's ({n})",
    'To confirm ({n})': 'Te bevestigen ({n})',
    'Proposed as the cover by the image model on this computer. C on another picture changes it.': 'Als omslag voorgesteld door het beeldmodel op deze computer. C op een andere foto verandert het.',
    'Select pictures (Ctrl or Shift for several), then mark them: Cover (one per album), Favourite, Wallpaper, Print, Share or Private. The same key again takes the mark away. Marks are written into the files when the album is made.': "Selecteer foto's (Ctrl of Shift voor meerdere) en markeer ze: Omslag (één per album), Favoriet, Achtergrond, Afdrukken, Delen of Privé. Dezelfde toets haalt de markering weg. De markeringen worden in de bestanden geschreven wanneer het album wordt gemaakt.",
    'Loading the face model…': 'Gezichtsmodel laden…',
    'Loading the image model…': 'Beeldmodel laden…',
    'Looking for dates and places…': 'Datums en plaatsen zoeken…',
    'No date to propose. Every file has a date that fits its folder\'s name, or no folder name gives a date ("2024-11-05 au 07 - Porto", "Été 2015"...).': 'Geen datum voor te stellen. Elk bestand heeft een datum die past bij de naam van zijn map, of geen mapnaam geeft een datum ("2024-11-05 au 07 - Porto", "Été 2015"...).',
    'No one to propose yet. Find the faces with the button above, then name a few: ShotTag proposes those people in your other photos.': "Nog niemand voor te stellen. Zoek de gezichten met de knop hierboven en geef er een paar een naam: ShotTag stelt die personen voor in uw andere foto's.",
    "No place to propose. Every file has a position and a place name, or nothing nearby in time, in a camera's GPS track or in a folder name gives one. Photos still without a position can be sent to the AI with the button above.": "Geen plaats voor te stellen. Elk bestand heeft een positie en een plaatsnaam, of niets geeft er een (een foto kort ervoor of erna, het GPS-spoor van een camera, een mapnaam). Foto's zonder positie kunnen met de knop hierboven naar de AI worden gestuurd.",
    # --- Photo scores
    "All albums": "Alle albums",
    "Comparing the best photos…": "De beste foto's vergelijken…",
    "Estimated cost: about {usd} US dollars, {most} if every answer were as long as allowed.": "Geschatte kost: ongeveer {usd} US-dollar, {most} als elk antwoord zo lang was als toegestaan.",
    "Google Gemini": "Google Gemini",
    "Photos of people go to {ai} with their faces visible: the score needs them. Each photo is sent at most {side} pixels wide, without its metadata, its file name or anyone's name. The face recognition data stays on this computer.": "Foto's van mensen gaan naar {ai} met zichtbare gezichten: de score heeft ze nodig. Elke foto wordt hoogstens {side} pixels groot verstuurd, zonder metadata, zonder bestandsnaam en zonder namen van personen. De gegevens voor gezichtsherkenning blijven op deze computer.",
    "Scored by {by}.": "Score van {by}.",
    "Scored by {by}. Place {top} in the album's top, by score.": "Score van {by}. Plaats {top} in de top van het album, volgens de score.",
    "Scored by {by}. Place {top} in the album's top: {top_by} compared the best photos side by side.": "Score van {by}. Plaats {top} in de top van het album: {top_by} vergeleek de beste foto's naast elkaar.",
    "The comparison failed, so the top follows the scores: {error}": "De vergelijking is mislukt, dus de top volgt de scores: {error}",
    "Then {model} compares each album's best photos ({n} in all) and sets its top.": "Daarna vergelijkt {model} de beste foto's van elk album ({n} in totaal) en bepaalt de top.",
    "This computer: free, nothing is sent": "Deze computer: gratis, er wordt niets verstuurd",
    "Top {n}": "Top {n}",
    "composition": "compositie",
    "emotion": "emotie",
    "people": "personen",
    "technique": "techniek",
    "top {n}": "top {n}",
    # --- The Photos page, the menu and the look
    'AI for keywords and scores':
        'AI voor trefwoorden en scores',
    'Add a keyword':
        'Trefwoord toevoegen',
    'All':
        'Alle',
    'Already in the file: {words}':
        'Al in het bestand: {words}',
    'Analyse the photos…':
        "Foto's analyseren…",
    'Anthropic Claude: Haiku looks, Sonnet picks the top':
        'Anthropic Claude: Haiku analyseert, Sonnet kiest de top',
    'Appearance':
        'Weergave',
    'Approve all':
        'Alles goedkeuren',
    'Approve and next (Enter)':
        'Goedkeuren en volgende (Enter)',
    'Approve the {n} photos (Enter)':
        "De {n} foto's goedkeuren (Enter)",
    'Auto':
        'Auto',
    'Auto follows Windows.':
        'Auto volgt Windows.',
    'Click to leave this keyword out, click again to keep it.':
        'Klik om dit trefwoord weg te laten, klik opnieuw om het te houden.',
    'Complete':
        'Aanvullen',
    'Composition':
        'Compositie',
    'Ctrl or Shift chooses several photos: a mark or a yes then counts for all of them.':
        "Met Ctrl of Shift kies je meer foto's: een markering of goedkeuring geldt dan voor allemaal.",
    'Dark':
        'Donker',
    'Emotion':
        'Emotie',
    'Every photo here is already done. Nothing was sent.':
        "Al deze foto's zijn al geanalyseerd. Er is niets verstuurd.",
    'Journal':
        'Logboek',
    'Keywords, scores, favourites, dates, places and people, written into the files of a folder you choose after you check them.':
        'Trefwoorden, scores, favorieten, datums, plaatsen en personen, geschreven in de bestanden van een map die je kiest, nadat je ze hebt nagekeken.',
    'Light':
        'Licht',
    'Looking at your photos…':
        "Je foto's worden geanalyseerd…",
    'Mark as':
        'Markeren als',
    'Mark as (dashed: suggested)':
        'Markeren als (stippellijn: voorgesteld)',
    'My photos':
        "Mijn foto's",
    'No photo here yet. Choose a folder first.':
        'Nog geen foto hier. Kies eerst een map.',
    'No score yet. Press Analyse the photos: the best ones then show here.':
        "Nog geen score. Druk op Foto's analyseren: de beste verschijnen dan hier.",
    'Nothing left to review here.':
        'Hier is niets meer na te kijken.',
    'Organise':
        'Ordenen',
    'Pick a folder. ShotTag reads it and every folder inside it, photos first, and proposes dates, places and people. The Photos page adds keywords, scores and marks. Nothing is changed yet.':
        "Kies een map. ShotTag leest ze met al haar submappen, eerst de foto's, en stelt datums, plaatsen en personen voor. De pagina Foto's voegt trefwoorden, scores en markeringen toe. Er wordt nog niets gewijzigd.",
    'Prices checked on {date}. Keys are kept in Windows Credential Manager. Before a photo leaves this computer to find a place, every face on it is covered. Photos sent for keywords and a score keep their faces visible.':
        "Prijzen gecontroleerd op {date}. Sleutels worden bewaard in Windows Referentiebeheer. Voor een foto deze computer verlaat om een plaats te vinden, wordt elk gezicht erop bedekt. Op foto's die voor trefwoorden en een score worden verstuurd, blijven de gezichten zichtbaar.",
    'Read the pictures of this folder for the search':
        "Foto's van deze map lezen voor het zoeken",
    'Skip':
        'Overslaan',
    'Sort into albums':
        'Sorteren in albums',
    'Suggested':
        'Voorgesteld',
    'Suggested keywords':
        'Voorgestelde trefwoorden',
    'Technique':
        'Techniek',
    'What is on each picture and the text inside it, read on this computer only.':
        'Wat op elke foto staat en de tekst erin, alleen op deze computer gelezen.',
    'Write…':
        'Schrijven…',
    'nobody, not counted':
        'niemand, telt niet mee',
    'Best': 'Beste',
    'Blurred, dark, accidental or very low-scored photos. A photo you marked, as Favourite for instance, never shows here.': "Wazige, donkere, per ongeluk genomen of heel laag gescoorde foto's. Een foto die je gemarkeerd hebt, bijvoorbeeld als Favoriet, komt hier nooit.",
    'Buy me a coffee': 'Trakteer me op een koffie',
    'Comparing photos taken moments apart…': "Foto's vergelijken die kort na elkaar genomen zijn…",
    'Del': 'Del',
    'Delete…': 'Verwijderen…',
    'Do them again': 'Opnieuw doen',
    'Documents': 'Documenten',
    'Estimated from the file numbers: {files}.': 'Geschat op basis van de bestandsnummers: {files}.',
    'Folders where nearly everything is worth deleting': 'Mappen waar bijna alles weg mag',
    'Like {app}? You can support it with a coffee on Ko-fi.': 'Vind je {app} handig? Je kunt het steunen met een koffie op Ko-fi.',
    'Memes, forwarded pictures and greeting cards.': 'Memes, doorgestuurde afbeeldingen en wenskaarten.',
    'Moving to the Recycle Bin…': 'Naar de Prullenbak verplaatsen…',
    'Near-duplicates': 'Bijna-dubbels',
    'Not one of these: take it out': 'Hoort hier niet: uit de lijst halen',
    'Nothing here.': 'Niets hier.',
    'Open in your browser': 'Openen in je browser',
    'Open its folder': 'De map openen',
    'Pictures of a phone or computer screen.': 'Afbeeldingen van een telefoon- of computerscherm.',
    'Receipts, tickets, labels, menus, signs: photographed to remember what they say.': 'Kassabonnen, tickets, etiketten, menukaarten, borden: gefotografeerd om te onthouden wat erop staat.',
    'Select all': 'Alles selecteren',
    'Select all but the best': 'Alles selecteren behalve de beste',
    'Selects the photos of {folder}': "Selecteert de foto's van {folder}",
    'Shots of the same scene taken moments apart. The best of each group comes first.': 'Opnames van hetzelfde tafereel kort na elkaar. De beste van elke groep staat vooraan.',
    'Skip them': 'Overslaan',
    'Skipping saves about {usd} US dollars.': 'Overslaan bespaart ongeveer {usd} Amerikaanse dollar.',
    'Some were done before the sections existed (worth deleting, memes, screenshots, documents): doing them again sorts them too.': 'Sommige zijn gedaan voor de secties bestonden (mag weg, memes, schermafbeeldingen, documenten): opnieuw doen sorteert ze ook.',
    'The AI scored them before these sections existed. You see the cost first.': 'De AI gaf ze een score voor deze secties bestonden. Je ziet eerst de kosten.',
    "The camera's clock was wrong. Its files move together, so their order and the time between them stay.": 'De klok van de camera stond fout. De bestanden schuiven samen op: hun volgorde en de tijd ertussen blijven.',
    'The video clock is {shift} off from the photos. The file numbers show it: {files}.': "De klok van de video's wijkt {shift} af van de foto's. De bestandsnummers tonen het: {files}.",
    'Worth deleting': 'Mag weg',
    'Writing stopped: {error}': 'Het schrijven is gestopt: {error}',
    'Skipped: the file was deleted or moved meanwhile.': 'Overgeslagen: het bestand is intussen verwijderd of verplaatst.',
}


PLURALS = {
    'Send {n} photo to {ai} ({model})?': ('{n} foto naar {ai} ({model}) sturen?', "{n} foto's naar {ai} ({model}) sturen?"),
    "{n} photo": ("{n} foto", "{n} foto's"),
    "Write {n} file": ("{n} bestand schrijven", "{n} bestanden schrijven"),
    "{n} file cannot hold these values and will be left alone.":
        ("{n} bestand kan deze waarden niet bevatten en blijft ongemoeid.",
         "{n} bestanden kunnen deze waarden niet bevatten en blijven ongemoeid."),
    "{n} file read.": ("{n} bestand gelezen.", "{n} bestanden gelezen."),
    "{n} file restored.": ("{n} bestand teruggezet.", "{n} bestanden teruggezet."),
    "{n} file will be changed.": ("{n} bestand wordt gewijzigd.", "{n} bestanden worden gewijzigd."),
    "{n} file written.": ("{n} bestand geschreven.", "{n} bestanden geschreven."),
    "{n} proposal to review.": ("{n} voorstel na te kijken.", "{n} voorstellen na te kijken."),
    "{n} to review": ("{n} na te kijken", "{n} na te kijken"),
    '{n} file not written: see the red State.': ('{n} bestand niet geschreven: zie de rode Status.', '{n} bestanden niet geschreven: zie de rode Status.'),
    '{n} album folder found, {m} read with this pattern.': ('{n} albummap gevonden, {m} gelezen met dit patroon.', '{n} albummappen gevonden, {m} gelezen met dit patroon.'),
    '{n} album': ('{n} album', '{n} albums'),
    '{n} album proposed.': ('{n} album voorgesteld.', '{n} albums voorgesteld.'),
    '{n} decision still open.': ('{n} beslissing staat nog open.', '{n} beslissingen staan nog open.'),
    '{n} file could not be moved and stayed where it was.': ('{n} bestand kon niet verplaatst worden en bleef staan.', '{n} bestanden konden niet verplaatst worden en bleven staan.'),
    '{n} file is already in its album and stays where it is.': ('{n} bestand staat al in zijn album en blijft staan.', '{n} bestanden staan al in hun album en blijven staan.'),
    '{n} file is on a drive with no Recycle Bin: ShotTag leaves it where it is.': ('{n} bestand staat op een schijf zonder Prullenbak: ShotTag laat het staan.', '{n} bestanden staan op een schijf zonder Prullenbak: ShotTag laat ze staan.'),
    '{n} file moved.': ('{n} bestand verplaatst.', '{n} bestanden verplaatst.'),
    '{n} file will be moved.': ('{n} bestand wordt verplaatst.', '{n} bestanden worden verplaatst.'),
    '{n} file will go to the Recycle Bin.': ('{n} bestand gaat naar de Prullenbak.', '{n} bestanden gaan naar de Prullenbak.'),
    '{n} file will go to the Recycle Bin. You can put it back from there.': ('{n} bestand gaat naar de Prullenbak. U kunt het daar terugzetten.', '{n} bestanden gaan naar de Prullenbak. U kunt ze daar terugzetten.'),
    '{n} picture': ('{n} foto', "{n} foto's"),
    '{n} picture to confirm': ('{n} foto te bevestigen', "{n} foto's te bevestigen"),
    '{n} picture to move.': ('{n} foto te verplaatsen.', "{n} foto's te verplaatsen."),
    '{n} to confirm': ('{n} te bevestigen', '{n} te bevestigen'),
    '{n} picture for “{q}”. Double-click one to see it in its folder.': ('{n} foto voor ‘{q}’. Dubbelklik op een foto om ze in haar map te zien.', "{n} foto's voor ‘{q}’. Dubbelklik op een foto om ze in haar map te zien."),
    'Send {n} photo to {ai} ({model}) for keywords, a score and suggested marks?':
        ('{n} foto naar {ai} ({model}) sturen voor trefwoorden, een score en voorgestelde markeringen?', "{n} foto's naar {ai} ({model}) sturen voor trefwoorden, een score en voorgestelde markeringen?"),
    'Write {n} file…':
        ('{n} bestand schrijven…', '{n} bestanden schrijven…'),
    '{n} photo already done: not sent again.':
        ('{n} foto al geanalyseerd: wordt niet opnieuw verstuurd.', "{n} foto's al geanalyseerd: worden niet opnieuw verstuurd."),
    '{n} photo could not be done: {error}':
        ('{n} foto kon niet geanalyseerd worden: {error}', "{n} foto's konden niet geanalyseerd worden: {error}"),
    '{n} photo done.':
        ('{n} foto geanalyseerd.', "{n} foto's geanalyseerd."),
    'Stopped: {n} file is still to write.':
        ('Gestopt: {n} bestand moet nog geschreven worden.', 'Gestopt: {n} bestanden moeten nog geschreven worden.'),
    '{n} file was deleted or moved meanwhile: skipped.':
        ('{n} bestand is intussen verwijderd of verplaatst: overgeslagen.', '{n} bestanden zijn intussen verwijderd of verplaatst: overgeslagen.'),
    'Sort {n} photo done before…':
        ('{n} eerder gedane foto sorteren…', "{n} eerder gedane foto's sorteren…"),
    'Delete {n} photo…':
        ('{n} foto verwijderen…', "{n} foto's verwijderen…"),
    '{n} photo here was already done by the AI.':
        ('{n} foto hier is al door de AI gedaan.', "{n} foto's hier zijn al door de AI gedaan."),
    '{n} file could not be deleted.':
        ('{n} bestand kon niet verwijderd worden.', '{n} bestanden konden niet verwijderd worden.'),
    '{n} file in the Recycle Bin.':
        ('{n} bestand in de Prullenbak.', '{n} bestanden in de Prullenbak.'),
}
