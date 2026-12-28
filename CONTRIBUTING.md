# Contributing

Bug reports and pull requests are welcome. This is a small personal project, so replies may take a while.

## Set up

You need Windows 10 or 11 and Python 3.12. An NVIDIA graphics card is needed for the check:
the face test must run on it.

```bat
setup_dev.bat
```

This creates `.venv` and downloads ExifTool, FFmpeg, the GeoNames place names, the face model
and the LFW face pairs into `vendor/`, about 1 GB in total. Then copy a few of your own photos
or videos into `tests/real_samples/`.

## Run it

```bat
.venv\Scripts\python.exe app.py
```

## Run the check

```bat
check.bat
```

It takes about 25 minutes and passes only if every test passes. A skipped test counts as a failure.
Each run is added to `docs/check_history.md`.

## Rules for changes

- **Do not weaken the check.** The face model stays at 99% or more on LFW, on the GPU, at the
  app's own threshold. Reading 10,000 files stays under 5 minutes.
- **Never damage an original.** Sidecar mode never opens it for writing. In-file mode checks every
  value in a new file before it replaces the original, keeps the old metadata bytes for undo
  (no copy of the file), and the picture data must stay byte for byte the same.
- **Nothing is written without confirmation, nothing is sent before the cost is shown.**
- **Face recognition stays on the computer.** Fingerprints and names are never sent. Cloud AI does see the photos as they are,
  and the screen must say so.
- **Only `Delete` reaches the Recycle Bin**, and only as a change that waits for Apply. Every key is in `shortcuts.py`.
- **Fix a bug with a test.** Add a test that fails first, then make it pass.
- **Keep tests independent.** `tests/helpers/` must not import the app, so an app bug can't vouch for itself.
- **Never commit a photo or a video.** Personal files stay out of the repository. Tests make their own.

## Build the installer

Install [Inno Setup 6](https://jrsoftware.org/isinfo.php) for your user account, then run:

```bat
build.bat
```

The result is `dist\ShotTag-Setup.exe`.
