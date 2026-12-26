# Testing

The check runs the whole test suite and passes only if every test passes. A skipped test counts as a failure.

```bat
check.bat
```

`check.py` runs pytest, writes `docs/.last_check.xml`, adds a row to `docs/check_history.md`,
and prints `CHECK PASSED` or `CHECK FAILED`.

## What the tests prove

| File | Proves |
| --- | --- |
| `test_write_safety.py` | Picture data byte-identical after an in-file write (JPEG, PNG, TIFF, WebP); whole file identical in sidecar mode; every value read back through ExifTool and Exiv2; undo restores every file by hash, including a sidecar another program wrote; a failed write restores the file; the dry run touches nothing. |
| `test_folder_names.py` | 59 real-style folder names, 18 of them bad ones (camera folders, screen sizes, future years). |
| `test_dates_end_to_end.py` | Scan, date proposals, sidecar, read back, undo. |
| `test_faces.py` | LFW verification ≥ 99% on the GPU at the app's threshold; naming one face finds the others; regions on a rotated photo; no network while reading faces. |
| `test_face_choices.py` | Ignoring faces, linking one to someone already named, and these answers surviving a written photo. |
| `test_reading_trouble.py` | ExifTool stopping during a read, long jobs that fail, the error log, and tests never touching the user's own data folder. |
| `test_places.py` | Towns from folder names; neighbours in time; no connection before the cost is accepted, with the network blocked; faces covered and metadata removed before sending; keys in Credential Manager. |
| `test_videos.py` | Each video kind: position read back by ExifTool and by a box reader in `tests/helpers`, samples unchanged, or "not possible" by name. |
| `test_keywords_places.py` | Names added as keywords next to the ones already there (IPTC, XMP, Lightroom hierarchy only when used); city, province, country and code from the position, offline, with borders deciding the country (Datça is in Türkiye though Kos is nearer); place text already there never replaced; values read back by ExifTool and Exiv2; undo by hash; the Lightroom reference file in `tests/real_samples` reads with its 3 people and its place. |
| `test_picture_guard.py` | A one-byte change injected into the picture or video data of the new file (JPEG, PNG, GIF, MP4) stops the write and leaves the original identical by hash; every writable format (JPEG, PNG, TIFF, WebP, GIF, MP4, MOV, M4V, 3GP) passes the picture check on a real write; a file the check cannot read is not written; the journal copy beside the photos holds no photo, follows every batch and undo, and undo works from it alone with the main journal deleted. |
| `test_takeout.py` | Takeout's name quirks; people, favourite, date and position written and read back. |
| `test_real_samples.py` | Your own files in `tests/real_samples`, copied first, in both modes. |
| `test_speed.py` | 10,000 generated files read and proposed in under 5 minutes. |
| `test_interface.py` | 500 proposals in one folder accepted in 2 actions; keys; dry run before writing; every page in each language. |
| `test_photos_page.py` | The Photos page: keywords, marks and scores approved with the keyboard, one cover per album, nothing written before Write, undo. |
| `test_sections.py` | Worth deleting, memes, screenshots, near-duplicates and documents; deleting to a faked Recycle Bin after one question; folders emptied; the Ko-fi link. |
| `test_deleted_files.py` | A file deleted, moved or locked while ShotTag writes is skipped and the rest written; Stop; the mask always closes; AI answers kept until written; photos already done skipped. |
| `test_action_camera.py` | GoPro folders: video clocks hours off, wrong years, missing dates and clock resets, from the file numbers; good clocks left alone. |
| `test_look.py` | Light, dark and Auto; no colour outside `theme.py`; the window fits a 1280 px screen. |
| `test_scores.py` | The score and its question, both engines faked, costs, scores written, read back and undone. |
| `test_languages.py` | Every string exists in English, French and Dutch with the same placeholders. |

## Independent helpers

`tests/helpers/` never imports the app. It has its own JPEG and PNG segment readers, an MP4 box
reader, a GoPro GPMF writer, and Exiv2 (pyexiv2) as the second metadata reader.

## Not covered by the check

The live Gemini and Claude calls need your API keys and cost money, so the check tests everything
up to the network (estimate, approval, the exact image sent, network blocked) but not a real answer.

## On GitHub

A push to the branch named in `.github/workflows/build.yml` runs the check on a clean Windows computer
(`check.py --on-github`), and builds the installer only if it passed. That computer has no NVIDIA card and
none of your photos: the tests listed in `tests/not_on_github.txt` do not run there and are named in the
result, and the model tests run on the processor. It is never a full pass; `check.bat` on your own
computer is. `tests/real_samples/reference.json` (never committed) holds what the Lightroom reference
photo should read as: `people`, `keywords`, `place` and `gps`.
