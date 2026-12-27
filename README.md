# ShotTag

[![ko-fi](https://ko-fi.com/img/githubbutton_sm.svg)](https://ko-fi.com/tophe323)

ShotTag writes who is in your photos, which ones are favourites, and when and where they
were taken, into the files themselves. It is meant for people moving their library out of
Google Photos who want to keep that information in their own files.

It reads a folder and all its subfolders, photos first, and proposes values. You accept or
reject them, by folder or by person, mostly with the keyboard. Nothing is written until you
have seen the list and said yes.

## What it proposes

- **Dates**, from the date and time in the file name (`IMG_20240216_093441.jpg`), then from folder names: "2022-05 - Malaga & Barcelona", "Été 2015", "13-20 juillet 2019",
  "Noël 2010", "Scans 1980s". A file with no date, a camera clock that was never set (2000-01-01)
  or a scan dated the day it was scanned gets a proposal. In a GoPro folder, the numbers in the file names say
  where each video belongs between the photos: a video clock that is hours off is corrected by that
  difference, and a camera set to the wrong year moves as a whole, so the order and times stay.
- **Places**, offline first: from a photo taken within the hour in the same folder, from a GoPro's
  own GPS track, or from the town in the folder name (GeoNames, no internet needed).
  For photos still without a place, you can ask Google Gemini (default) or Anthropic Claude.
  Before anything is sent you see the number of photos and the estimated cost, and you say yes.
  Faces are covered with a grey box and all metadata removed before a photo leaves your computer.
- **People**: faces are found and compared on your computer, on an NVIDIA graphics card when there
  is one. Name a face once, and ShotTag proposes that person everywhere else. A face can join someone
  already named without typing the name again, or be ignored for good (and brought back). Look through the
  proposals as a list or as thumbnails (100, 200 or 400 %), best or weakest match first, and zoom into a photo
  with the mouse wheel. "Manage known faces" shows every face taken for a person, to correct the wrong ones.
  The face model scores 99.5% on the standard LFW test at the setting ShotTag uses.
- **Google Takeout**: if the folder is a Takeout export, the JSON file beside each photo gives
  people, date and position. Its favourites show as suggestions on the Photos page.

## How it writes

You choose one of two ways:

- **In the file** (default). Only the metadata changes; the picture data stays byte for byte the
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
While you review an album, you can select pictures and mark the part they play, in
`shottag:Role`: Cover (one per album, proposed by the image model; you can change it), Favourite,
Wallpaper, Print, Share and Private. The marks are written into the files when the album is made.

## The Photos page

One look at each photo gives three things: keywords, a score out of 100, and suggested marks
(Favourite, Wallpaper, Print). You leave out the keywords you do not want, add your own, and mark
the photo with one key: F Favourite, W Wallpaper, C Cover, P Print, S Share, H Private. Enter
approves the photo and goes to the next. A dashed outline is only a suggestion. The page also
works by hand, without any AI.

The score adds four parts of 0 to 25: technique, composition, people, and emotion and memory. With
nobody in the photo, People is left out and the other three are scaled back to 100. The best make
the album's top 5 or top 10. You choose the engine in Settings:
- Claude (default): Haiku looks at every photo, then Sonnet compares the best 25 side by side and sets the top;
- Gemini: it looks at every photo, and the top follows the scores;
- this computer: free, nothing is sent. Simple keywords, a rough score, and no suggested marks.

With Claude or Gemini, photos leave the computer with faces visible, at most 1000 pixels wide and
without metadata or names. ShotTag first shows how many photos would go and what it should cost.
What you approve is written like any other change: the keywords, `shottag:Role` for the marks,
`shottag:Score` (0 to 100), `shottag:ScoreTechnique`, `ScoreComposition`, `ScorePeople` (absent
when nobody is in the photo), `ScoreEmotion`, `ScoreBy` (the model), `Top` (the place, 1 to 10) and
`TopBy`. Favourite also gives the photo five stars. A score alone never touches the stars. Scores
from different models do not compare, so changing engine scores the album again.

The menu lists five sections under Photos: Worth deleting, Memes, Screenshots, Near-duplicates and
Documents (receipts, tickets, labels, signs). The AI puts a photo in one of them during the same look
(`shottag:Kind`); near-duplicates are found on this computer, with the best shot of each group first.
Worth deleting also names the folders where nearly everything is. If the AI is wrong, right-click and take
the photo out.

Right-click a photo to open its folder or delete it; the Delete key works too, on one photo or
several (Ctrl, Shift). ShotTag asks once, then sends them to the Recycle Bin. Nothing is ever deleted by itself.

Photos the AI already looked at are skipped unless you ask to do them again. Each answer is kept on this
computer as soon as it arrives, so closing the app before Write loses nothing. A file deleted or
moved while ShotTag writes is skipped, and the rest goes on.

The search box finds pictures by keywords, people, place, album, words like "cat on a sofa", and
the text inside them (a number plate, a sign). For that, its page reads the folder once, on this
computer: the SigLIP model looks at each picture and Windows' own OCR reads the text, which stays
in ShotTag's search index and is not written into the files.

The look follows Windows, light or dark; you can choose one in Settings.

## Sort my pictures

Point ShotTag at the folder your phone fills (Camera Uploads, DCIM). It groups the pictures into
events by time and place, and proposes an album folder for each, named after your own pattern
(set in Settings, found from your existing album folders). Pictures that probably belong but do not
fit cleanly, such as the ones at the airport the day a trip starts, are asked about with the
reason. Screenshots, memes and poor pictures are set apart for you to keep or delete. Nothing moves
before a dry run and your yes; a file is never overwritten; deleting means the Recycle Bin; every
move can be undone. The album's name is written into each file (XMP-iptcExt:Event). Videos (MP4, MOV, M4V, 3GP, GoPro, DJI) get
their date and position in the QuickTime tags phones use; AVI, MTS, MPG, WMV and MKV cannot
hold a position, and ShotTag says so for each such file.

Every write is in the journal with the old value. Undo puts every file of a batch back exactly
as it was, checked by hash.

The interface is in French, English and Dutch.

If a file cannot be read, ShotTag reads the others and says which one was left out. What it did and what
went wrong is in `%LOCALAPPDATA%\ShotTag\logs` (Settings, Open the log folder). The log stays on your
computer and names your files, so look before you attach it to an issue.

## Install

Download `ShotTag-Setup.exe` from the [releases](https://github.com/tophe323/ShotTag/releases).
It installs for your Windows account only, no administrator password.

## Sponsor this project

* [ko-fi.com/tophe323](https://ko-fi.com/tophe323)

## For developers

See [CONTRIBUTING.md](CONTRIBUTING.md).
