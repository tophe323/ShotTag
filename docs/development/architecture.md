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
    ui --> photosui["photosui"]
    photosui --> score["score"]
    score --> ai
    score --> faces
    score --> tagger["tagger"]
    writer --> exif
    writer --> journal
```

## What each module does

| Module | Job |
| --- | --- |
| `ui.py` | The window: a dark menu (folder, photos, dates, places, people, albums, journal, settings), the start page, the review tables, Settings, and the dry run dialog. |
| `theme.py` | The only place for a colour. The ORB look, light and dark: palettes, stylesheet, `apply_theme`, status pills, table setup. |
| `widgets.py` | Small parts drawn by ShotTag: outline icons, menu entries, segments, mark tiles, score bars, and `Busy`, the mask with the progress box. |
| `scan.py` | Walks a folder and its subfolders, photos first, and reads date, position, rating, people and face regions in batches of 50 files. A batch ExifTool stops on is read again in halves; a file it never reads is left out and reported. A sidecar beside a file counts as part of it. Reads GoPro and DJI GPS tracks of videos that have no position in their tags. |
| `exif.py` | One ExifTool process kept open (`-stay_open`). A write that ExifTool only partly did counts as failed. |
| `folderdate.py` | Dates and place text out of folder names, in French, English, Dutch, Spanish, German and Italian. |
| `proposals.py` | The `Proposal` record and the date proposals. Reasons are stored in English and translated when shown. |
| `geocode.py` | Town names to positions, offline, from GeoNames. A village needs its country in the path or in the library. |
| `places.py` | Position proposals: camera GPS track, a neighbour photo within the hour, the town in the folder name. |
| `errors.py` | The error log in `%LOCALAPPDATA%\ShotTag\logs`: what was read and written, errors nobody caught (also shown), native crashes, and where the program was when the window stopped answering for a minute. |
| `faces.py` | Face detection (SCRFD) and fingerprints (ArcFace) with ONNX Runtime on the GPU. Region conversion between upright and stored pixels. |
| `people.py` | The face index (`faces.sqlite`), groups of unnamed faces, the faces you ignored, and proposals for named people. Your answers follow a face when its photo is read again. |
| `ai.py` | The scenery question to Gemini or Claude: prices, cost estimate, the approval it needs, the image that is sent (faces covered, no metadata). |
| `score.py` | Photo scores: the question, the score's arithmetic, which folder is an album, the cost of both steps, the calls to Claude and Gemini, the comparison that sets the top, and the engine on this computer. |
| `sequence.py` | Dates in a GoPro folder: the file numbers place each video between the photos, so a clock that is hours off, a missing date or a wrong year is found and corrected as a whole. |
| `answers.py` | The AI's answers not written yet (`answers.sqlite`, by path, size and time), so an answer paid for survives a close and is not asked for twice. |
| `photosui.py` | The Photos page and its sections (`SECTIONS`), deleting, the grid, the photo chosen with its keywords, score and marks, the question before anything is sent, and the analysis run. |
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
