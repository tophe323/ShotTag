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
    "Favourites": "Favorieten",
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
    "In the file itself, after a backup copy": "In het bestand zelf, na een reservekopie",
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
    "The file says {old}, outside the folder's dates.": "Het bestand zegt {old}, buiten de datums van de map.",
    "From the folder name “{text}”.": "Uit de mapnaam ‘{text}’.",
    "Recognised from the scenery by {ai}.": "Herkend aan het landschap door {ai}.",
    "From Google Takeout.": "Uit Google Takeout.",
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
    'No usable NVIDIA graphics card: faces are read on the processor, much slower.': 'Geen bruikbare NVIDIA-grafische kaart: gezichten worden door de processor gelezen, veel trager.',
    'Looking for faces…': 'Gezichten zoeken…',
}

PLURALS = {
    "{n} photo": ("{n} foto", "{n} foto's"),
    "Write {n} accepted change…": ("{n} aanvaarde wijziging schrijven…", "{n} aanvaarde wijzigingen schrijven…"),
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
}
