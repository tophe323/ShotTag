# Architecture

ShotTag is a Python package, `shottag/`, with a Qt (PySide6) interface on top. A scan turns every source of
information into proposals. The pages show them for a yes or a no. Apply, after a preview, moves files, writes details
through ExifTool and fills the Recycle Bin, all in one journal entry.

## From a folder to a change

```mermaid
flowchart LR
    folders["folders: two questions"] --> pipeline["pipeline: one scan"]
    pipeline --> session["session: virtual folders"]
    pipeline --> proposals["proposals: details"]
    session --> commit["commit: preview, then apply"]
    proposals --> commit
    commit --> moves["moves"]
    commit --> writer["writer"]
    moves --> journal["journal"]
    writer --> journal
    workspace["workspace: answers kept"] <--> session
    workspace <--> proposals
```

## The window

| Module | Job |
| --- | --- |
| `ui.py` | The window: opens a folder, runs the scan, holds the proposals, previews and applies, undoes. |
| `shell.py` | The frame: the menu, the strip with the folder and its progress, the tabs of a page, the close question, what was read. |
| `folders.py` | Folders and the setup screen: albums, Cloud AI, count and cost. |
| `photosui.py` | The Photos page: virtual folders, the grid, one photo with its details and marks. |
| `review.py` | One pattern for suggestions answered one by one. Dates and places use it as it is. |
| `peopleui.py` | Name new faces, Confirm matches, Known faces. |
| `searchui.py`, `journalui.py`, `settingsui.py` | Search, Journal, Settings. |
| `previews.py` | The small pictures: HEIC photos read beside the window, five pictures taken out of each video and kept on this PC. Lets go of every file while changes are applied or undone. |
| `playing.py` | The video player of the full screen view. |
| `shortcuts.py` | Every key of every page, in one table. |
| `theme.py` | The only place for a colour: the ORB look, light and dark. |
| `widgets.py` | Small parts drawn by ShotTag: icons, segments, score bars, and `Busy`, the mask with the progress box. |

## The scan

| Module | Job |
| --- | --- |
| `pipeline.py` | One scan, beside the window: read, faces, blurred and repeated photos, identical files, Cloud AI, albums. One Stop ends it and everything done is kept. |
| `scan.py` | Walks a folder, photos first, and reads the metadata in batches of 50 files. A batch ExifTool stops on is read again in halves; a file it never reads is left out and reported. Reads GoPro and DJI GPS tracks. |
| `exif.py` | One ExifTool process kept open (`-stay_open`). A write that ExifTool only partly did counts as failed. |
| `filedate.py`, `folderdate.py` | Dates out of file names, dates and place text out of folder names (French, English, Dutch, Spanish, German, Italian). |
| `sequence.py` | Dates in a GoPro folder, from the file numbers. |
| `album.py` | Which folders make one album, and what its other photos say about a missing place or time. |
| `geocode.py`, `places.py` | Towns and positions, offline, and the position proposals. |
| `takeout.py` | Google Takeout's JSON files. |
| `faces.py`, `people.py` | Face detection and fingerprints with ONNX Runtime, the face index, groups, names, faces ignored. A face is compared with what is typical of a person; named faces far from it are left out, and your answers turn the likeness into a chance. On this computer only. |
| `suggest.py` | Screenshots, received pictures, blur, exposure, near-copies: measured on this computer. |
| `copies.py` | The same picture data under two names, and which copy to keep. Likely copies are found first by size, fingerprint and a few parts of a video, so that few files are read whole. |
| `calendars.py` | Your calendar, read from its private address, to name an album after an event. Its events are never sent, and its address is never logged. |
| `look.py` | The one Cloud AI question: what is asked, what it costs, what comes back, and a name for each album. |
| `ai.py`, `keys.py` | The providers, their prices, the approval without which nothing is sent, how a question goes out; the keys, in Windows Credential Manager. |
| `score.py` | The score's arithmetic, and the copy of the photo that is sent. |
| `sorting.py`, `library.py` | Albums from time and place; where they go and how their folders are named. |

## What is decided, and what is written

| Module | Job |
| --- | --- |
| `proposals.py` | The `Proposal` record, the reasons, the date proposals. |
| `session.py` | The virtual folders of the open folder: where each file would go if you applied now. |
| `workspace.py` | Answers and choices not applied yet, and what was read of each file, per folder. |
| `answers.py` | Cloud AI's answers, by path, size and time, so that one paid for is not asked for twice. |
| `commit.py` | One Apply: moves, details, Recycle Bin, and one undo for the first two. |
| `moves.py` | Moves with a hash check, never over another file; the Recycle Bin. |
| `writer.py` | Dry run, write with read-back and picture check, undo byte for byte. |
| `journal.py` | Each file's old values, or only the byte range that changed. A copy goes beside the photos, in `.shottag`. |
| `index.py` | The search index. |
| `errors.py` | The error log in `%LOCALAPPDATA%\ShotTag\logs`. |

## Runtime data

The data folder, `%LOCALAPPDATA%\ShotTag` unless you chose another, holds `settings.json`, `journal.sqlite`, `faces.sqlite`,
`workspace.sqlite`, `answers.sqlite` and `index.sqlite`. No copies of photos. The face fingerprints stay there and are never
sent anywhere. The pictures of videos are in `%LOCALAPPDATA%\ShotTag\previews`
and are made again when missing. The files of 0.6.2 are read as they are, and what 0.7 does not use in them is left in place.

## Where values go

| Value | Photo, in the file | Video, in the file | Sidecar `.xmp` |
| --- | --- | --- | --- |
| Date | `EXIF:DateTimeOriginal`, `EXIF:CreateDate` | `QuickTime:CreateDate`, `Keys:CreationDate` | `XMP-exif:DateTimeOriginal`, `XMP-photoshop:DateCreated`, `XMP-xmp:CreateDate` |
| Position | `EXIF:GPSLatitude/Longitude` and refs | `Keys:GPSCoordinates`, `UserData:GPSCoordinates` | `XMP-exif:GPSLatitude/Longitude` |
| Description | `XMP-dc:Description`, `IPTC:Caption-Abstract`, `EXIF:ImageDescription` | — | `XMP-dc:Description` |
| Favourite | `XMP-xmp:Rating` = 5 | same | same |
| People | `XMP-iptcExt:PersonInImage` | same | same |
| Face regions | `XMP-mwg-rs:RegionInfo`, relative to the stored pixels | — | same |
