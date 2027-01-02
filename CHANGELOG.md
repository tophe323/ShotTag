# Changelog

## 0.8.0

- The card on the right can be made wider: drag its left edge, and the photo grows with it. Every page keeps the width.
- Photos can be put in order by score, by file name, oldest first or newest first.
- HEIC photos show, in the grid and large. They now also count for faces, blur, near copies and Cloud AI, which could not
  read them before.
- A video shows five pictures taken from start to end, one after the other. It plays with Space, with pause, sound and a
  bar to move along.
- Someone is suggested from a chance of 80 %, and Settings, Faces changes that. The percentage is now worked out from the
  faces you named and refused. Before, it was how much two faces looked alike.
- A wrong name no longer brings more wrong ones. A face is compared with what is typical of a person, and not with each
  face that carries the name: one cat named by mistake used to bring the other cats. A face close to one you refused is
  not suggested either.
- People, Known faces, "Names to check" lists named faces that look nothing like the others of that person. Nothing
  changes until you say so.

## 0.7.2

- Identical files are found: the same photo or video under another name, whatever its details say. Review junk shows
  them under "Copies", with the copy to keep: the one ShotTag wrote to, else the one with the most details. If the
  other copy has a detail the kept one lacks, it says so.
- An album can be named after your calendar. Give its private address in Settings, General. ShotTag only reads it, and
  your events are not sent to Cloud AI. Repeated events are left out.
- Names for new albums are suggested in French (Lisbonne, not Lisbon). Settings, General changes it to English.

## 0.7.1

Never released on its own.

- Places come from the other photos of the same album, whoever took them, before the album's name. A folder inside an
  album ("Luna", "GoPro") is no longer taken for a town.
- Photos without a time no longer all get 12:00: they follow the camera's file numbers, or are spread in the order of
  their names over the hours of the album's other photos. The reason says it is an estimate.
- A camera's empty position (0,0) counts as no position.
- A button on the photo at the right opens it full screen.
- "Show ignored faces" stands above the list, so that an ignored person is easy to bring back.

## 0.7.0

Built for testing, never released on its own.

A new interface, with one way through it: open a folder, answer two questions, check, apply.

- One setup screen instead of a separate "Sort my pictures": albums yes or no, Cloud AI yes or no, with the number of
  photos and the cost.
- One scan that reads, finds faces, asks Cloud AI and suggests albums. Stop keeps what is done, and a folder you come
  back to goes on where it was.
- The Photos page shows where each file would go. Albums, junk, screenshots and the Recycle Bin are only shown there
  until you apply.
- One "Apply changes…" for details, moves and deletions, with a full list first. One line in the Journal takes it back.
- Everything you decide is kept when you close the app, and `Ctrl+Z` takes back the last decision.
- Cloud AI looks at each photo once, for keywords, a description, a score, the text in it, and a place or date it can
  read. No second comparison by another model. The description is written into the photo with your yes, unless it has one.
- `Delete` is the only key that puts a photo in the Recycle Bin.
- The app is in English only. Folder names in French, Dutch and other languages are still understood.
- Gone: the picture model on this computer (keywords, memes, search in plain words) and Windows' text reading. The
  installer no longer carries the model's 390 MB. What they found before is still searchable.
- Gone: the marks Print, Share and Private. Those already in your files stay there.

## 0.3.0 to 0.6.2

See the notes of each [release](https://github.com/tophe323/ShotTag/releases). Among them:

- Before a written file replaces the original, its picture or video data is compared with the
  original's, without metadata. Any difference, or a file type the check cannot read, leaves the
  original untouched and marks the file failed, in red.
- A copy of the journal is kept beside the photos (hidden `.shottag` folder) after each batch.
  Undo works from it when the journal on this computer is lost. It holds metadata, never photos.

## 0.2.0 (2026-12-07), first public release

0.1.0 was never published.

- Reads a folder and its subfolders, photos first.
- Proposes dates from folder names ("2022-05 - Malaga & Barcelona", "Été 2015", "Noël 2010").
- Review by folder with keyboard shortcuts; nothing is written before a dry run and your confirmation.
- Writes into the file itself by default, or into an XMP sidecar. No copy of the original is kept: the journal
  keeps the old metadata, and undo puts each file back exactly, checked by hash.
- Faces found and compared on this computer (NVIDIA graphics card when there is one): name a person once.
- Places: a GoPro's own GPS track, a photo taken within the hour, the town in the folder name (offline),
  or Gemini or Claude after you see the cost and say yes. Faces are covered before a photo is sent.
- Videos: date and position in MP4, MOV, M4V, 3GP, GoPro and DJI files.
- Google Takeout: people, favourites, dates and positions from its JSON files.
- French, English and Dutch.
- People also written as keywords, and the place as text (city, province, country, code), as Lightroom Classic does.
- Same look as ClipShrink: dark left pane with the steps, white cards, green and navy buttons, status pills, a welcome page.
