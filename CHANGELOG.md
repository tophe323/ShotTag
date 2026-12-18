# Changelog

## Unreleased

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
