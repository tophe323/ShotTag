# ShotTag

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/tophe323)

ShotTag writes who is in your photos, which ones are favourites, and when and where they
were taken, into the files themselves. It is meant for people moving their library out of
Google Photos who want to keep that information in their own files.

There is one way through it:

1. Open a folder. ShotTag asks two questions: do you want albums, and do you want Cloud AI. The number of photos
   and the cost are on the screen before you answer.
2. Scan. ShotTag reads the files, finds the faces, and suggests dates, places, names, keywords and albums.
3. Go through the suggestions. Your files have not changed yet, and you can close the app and come back later.
4. Press **Apply changes…**, read the list of everything that will happen, and say yes.

## What it promises

- Nothing is written, moved or deleted without your yes, after a list of what will change.
- Every write and every move can be undone from the Journal. Deleted files go to the Windows Recycle Bin.
- The picture itself never changes, only its metadata.
- Faces are found and compared on your computer only. Cloud AI does see the faces in the photos you send, and the
  screen says so each time.
- The number of photos and the cost are always shown before anything is sent.

## What it proposes

- **Dates**, from the date and time in the file name (`IMG_20240216_093441.jpg`), then from folder names: "2022-05 - Malaga & Barcelona", "Été 2015", "13-20 juillet 2019",
  "Noël 2010", "Scans 1980s". A file with no date, a camera clock that was never set (2000-01-01)
  or a scan dated the day it was scanned gets a proposal. In a GoPro folder, the numbers in the file names say
  where each video belongs between the photos: a video clock that is hours off is corrected by that
  difference, and a camera set to the wrong year moves as a whole, so the order and times stay.
  When only the day is known, the time is estimated from the file numbers, or from the hours of the album's other
  photos, keeping the order of the names. The reason shown says it is an estimate.
- **Places**, offline first: from a GoPro's own GPS track, from the other photos of the same album (a
  folder split by camera or by friend is one album), or from the town the album is named after (GeoNames, no
  internet needed). When the album's photos do not agree on one place, nothing is guessed from them.
  With Cloud AI, a place recognised in the picture is suggested for a photo that has none.
- **People**: faces are found and compared on your computer, on an NVIDIA graphics card when there
  is one. Name a face once, and ShotTag proposes that person everywhere else. A face can join someone
  already named without typing the name again, or be ignored for good (and brought back). Look through the
  proposals as a list or as thumbnails (100, 200 or 400 %), best or weakest match first, and zoom into a photo
  with the mouse wheel. "Known faces" shows every face taken for a person, to correct the wrong ones.
  Someone is suggested from a chance of 80 %, or another limit you choose in Settings. The percentage comes from your own
  answers: how often a face that much alike was right, among the faces you named and refused. "Names to check" lists
  named faces that look nothing like the others, such as a cat named by mistake. They are not used to find more.
  The face model scores 99.5% on the standard LFW test at the setting ShotTag uses.
- **Google Takeout**: if the folder is a Takeout export, the JSON file beside each photo gives
  people, date and position. Its favourites show as suggestions on the Photos page.

## How it writes

In the file, unless you choose otherwise in Settings, Advanced:

- **In the file**. Only the metadata changes; the picture data stays byte for byte the
  same. No copy of your photos is made: the journal keeps only the old metadata (about 1% of a
  photo, less for a video), which is enough for Undo to rebuild each file exactly.
  Before a written file replaces the original, ShotTag compares the picture or video data of
  both, without metadata. If they differ, or the check cannot run for that type of file, the
  original stays as it was and the file is marked in red.
  After each batch, a copy of the journal goes into a hidden `.shottag` folder beside the photos.
  If the journal on this computer is lost, Undo works from that copy. Programs that never look for
  a sidecar still see the values: Windows Explorer shows the date, the position and the stars.
- **Beside each file**: `photo.jpg.xmp`, read by digiKam, darktable, Immich and others.
  The photo itself is never opened for writing. Use this for camera RAW files, and for videos
  in formats that cannot hold the values (AVI, MTS, MPG, WMV, MKV).

Open standards, through ExifTool, the way Lightroom Classic writes them: EXIF dates and GPS,
XMP `xmp:Rating` 5 for favourites, IPTC `PersonInImage` for names, MWG face regions. Each name
is also added as a keyword (IPTC Keywords and XMP `dc:subject`, and Lightroom's
`hierarchicalSubject` when the file already uses it); keywords already there are kept.
When a photo has a position, ShotTag proposes its city, province or state, country and country
code as text (IPTC and XMP), looked up offline in GeoNames and Natural Earth's country borders.
Place text already in a file is never replaced.
With every change, ShotTag also writes its own mark in the file's XMP (namespace
`https://github.com/tophe323/ShotTag/ns/1.0/`): `shottag:Version`, the version that wrote it, and
`shottag:Done`, the analyses the file went through (`seen-1`...). A later version proposes again
only what a new or improved analysis adds; files a version already went through are left alone.
The mark is never written on its own, and Undo removes it with the rest.

## The Photos page

The folders on the left are not real yet: they show where each file would go. Suggested albums, Screenshots, Memes,
Review junk and the Recycle Bin are all there, and nothing moves before Apply.

- **Albums** group your photos by time and place, and are named after your own pattern, found from the album folders
  you already have. Use, rename or merge them. A photo that may belong to an album, such as the one at the airport on
  the first day, stays out and says why. The album's name is written into each file (XMP-iptcExt:Event).
- **Album names** are suggested in French or English, your choice in Settings. Give ShotTag the private address of your
  calendar there (Google Calendar: "Secret address in iCal format") and an album takes the name of that day's event. The
  calendar is only read, on your PC: its events are not sent to Cloud AI, and the address is kept with your keys.
- **Identical files** are the same photo or video under another name, compared by picture data, so changed details do not
  matter. They wait in Review junk, next to the copy to keep: the one ShotTag wrote to, else the one with the most details.
- **Review junk** also holds what looks blurred, dark, repeated or not worth keeping, with the reason and who says so
  (your computer or Cloud AI). You keep each photo or put it in the Recycle Bin.
- **Marks**: Favourite, Wallpaper and Cover (one per album), written as `shottag:Role`. Favourite also gives five
  stars. The marks Print, Share and Private of older versions stay in the files.

- **Order**: by score, by file name, oldest or newest first.
- **Videos** show five pictures from start to end, one after the other, and play with `Space` or the button on them. The
  small pictures are kept in `%LOCALAPPDATA%\ShotTag\previews`, at most 400 MB. HEIC photos show like the others.
- **A bigger photo**: drag the left edge of the card on the right. Every page keeps that width.

The keys are the same everywhere: `A` yes, `R` no, `F` `W` `C` marks, `M` move, `N` next, `Space` large, `Ctrl+Z` take
back. Only `Delete` puts a photo in the Recycle Bin, and it waits for Apply like the rest.

## Cloud AI

It is optional, with Claude or Gemini and your own key. Each photo is looked at once. The answer holds keywords, a
description, the text in the picture, a score out of 100, what kind of picture it is, and sometimes a place or a date
read on it. Photos are sent as they are, faces visible, at most 1000 pixels wide, without metadata, file names or names
of people. 1,000 photos cost about $0.59 with Claude Haiku (prices of December 2026).

You can stop at any moment and go on later. An answer is kept on your computer as soon as it arrives, so no photo is
paid for twice.

What you accept is written like any other change: the keywords, the description (XMP `dc:description`, IPTC caption, EXIF
`ImageDescription`; never over a text already there), `shottag:Score` (0 to 100),
`shottag:ScoreTechnique`, `ScoreComposition`, `ScorePeople` (absent when nobody is in the photo), `ScoreEmotion`,
`ScoreBy` (the model) and `shottag:Kind`. The text read in a picture stays on your computer, for the search.

Without Cloud AI, dates, places, faces, albums, near-copies and blurred photos still work. Memes and the search in plain
words need it.

## Search

The search finds every photo ShotTag has read, in whichever folder, by name, date, place, person, album and keyword. For
photos Cloud AI has seen, it also finds the description and the text in the picture.

## Videos

MP4, MOV, M4V, 3GP, GoPro and DJI files get their date and position in the QuickTime tags phones use. AVI, MTS, MPG, WMV
and MKV cannot hold a position, and ShotTag says so for each such file.

## When something goes wrong

Every write is in the journal with the old value. Undo puts every file of a batch back exactly
as it was, checked by hash.

If a file cannot be read, ShotTag reads the others and says which one was left out. What it did and what
went wrong is in `%LOCALAPPDATA%\ShotTag\logs` (Settings, Advanced). The log stays on your
computer and names your files, so look before you attach it to an issue.

## Install

Download `ShotTag-Setup.exe` from the [releases](https://github.com/tophe323/ShotTag/releases).
It installs for your Windows account only, no administrator password.

## Sponsor this project

* [ko-fi.com/tophe323](https://ko-fi.com/tophe323)

## For developers

See [CONTRIBUTING.md](CONTRIBUTING.md).
