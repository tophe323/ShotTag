# Architecture

ShotTag is a Python package, `shottag/`, with a Qt (PySide6) interface on top. Every source of
information produces proposals; the interface shows them for review; the writer turns the
accepted ones into ExifTool commands, after a dry run.

## Module map

Solid arrows point from the importing module to the imported one. `config`, `tools` and `i18n`
are left out because most modules use them.

```mermaid
flowchart LR
    ui["ui"] --> scan["scan"]
    ui --> proposals["proposals"]
    ui --> places["places"]
    ui --> takeout["takeout"]
    ui --> people["people"]
    ui --> ai["ai"]
    ui --> writer["writer"]
    ui --> journal["journal"]
    ui --> settings["settings"]
    ui --> keys["keys"]
    scan --> exif["exif"]
    proposals --> folderdate["folderdate"]
    places --> folderdate
    places --> geocode["geocode"]
    people --> faces["faces"]
    ai --> faces
    ui --> scoreui["scoreui"]
    scoreui --> score["score"]
    score --> ai
    score --> faces
    score --> tagger["tagger"]
    writer --> exif
    writer --> journal
```

## What each module does

| Module | Job |
| --- | --- |
| `ui.py` | The window, laid out as ClipShrink's: a dark left pane with its steps (find photos, dates, places, people, favourites, keywords, highlights, journal and undo), Settings at its foot, a welcome page, and the dry run dialog. |
| `theme.py` | The look shared with ClipShrink: its stylesheet and light palette copied unchanged, the same colours on the widgets only ShotTag uses, status pills, table setup. When ClipShrink's look changes, copy its `STYLE` and `apply_theme` here. |
| `scan.py` | Walks a folder and its subfolders, photos first, and reads date, position, rating, people and face regions in batches of 250 files. A sidecar beside a file counts as part of it. Reads GoPro and DJI GPS tracks of videos that have no position in their tags. |
| `exif.py` | One ExifTool process kept open (`-stay_open`). A write that ExifTool only partly did counts as failed. |
| `folderdate.py` | Dates and place text out of folder names, in French, English, Dutch, Spanish, German and Italian. |
| `proposals.py` | The `Proposal` record and the date proposals. Reasons are stored in English and translated when shown. |
| `geocode.py` | Town names to positions, offline, from GeoNames. A village needs its country in the path or in the library. |
| `places.py` | Position proposals: camera GPS track, a neighbour photo within the hour, the town in the folder name. |
| `faces.py` | Face detection (SCRFD) and fingerprints (ArcFace) with ONNX Runtime on the GPU. Region conversion between upright and stored pixels. |
| `people.py` | The face index (`faces.sqlite`), groups of unnamed faces, and proposals for named people. |
| `ai.py` | The scenery question to Gemini or Claude: prices, cost estimate, the approval it needs, the image that is sent (faces covered, no metadata). |
| `score.py` | Photo scores: the question, the score's arithmetic, which folder is an album, the cost of both steps, the calls to Claude and Gemini, the comparison that sets the top, and the engine on this computer. |
| `scoreui.py` | The Highlights step: the album's top 5 or 10, the question before anything is sent, the scores to review. |
| `takeout.py` | Finds each file's Google Takeout JSON despite Takeout's name quirks and turns it into proposals. |
| `writer.py` | Dry run (`plan`), write with read-back and journal (`apply`), and `undo`. |
| `journal.py` | SQLite journal: each file's old values, hashes before and after, the sidecar's old bytes, or for an in-file write only the byte range that changed (no copy of the file). After each batch, the folder's batches are copied to `.shottag/journal.sqlite` beside the photos. |
| `keys.py` | API keys in Windows Credential Manager. |
| `settings.py` | The user's choices in `settings.json`. |

## Runtime data

`%LOCALAPPDATA%\ShotTag` holds `settings.json`, `journal.sqlite` and `faces.sqlite`. No copies of photos.
The face fingerprints stay there and are never sent anywhere.

## Where values go

| Value | Photo, in the file | Video, in the file | Sidecar `.xmp` |
| --- | --- | --- | --- |
| Date | `EXIF:DateTimeOriginal`, `EXIF:CreateDate` | `QuickTime:CreateDate`, `Keys:CreationDate` | `XMP-exif:DateTimeOriginal`, `XMP-photoshop:DateCreated`, `XMP-xmp:CreateDate` |
| Position | `EXIF:GPSLatitude/Longitude` and refs | `Keys:GPSCoordinates`, `UserData:GPSCoordinates` | `XMP-exif:GPSLatitude/Longitude` |
| Favourite | `XMP-xmp:Rating` = 5 | same | same |
| People | `XMP-iptcExt:PersonInImage` | same | same |
| Face regions | `XMP-mwg-rs:RegionInfo`, relative to the stored pixels | — | same |
