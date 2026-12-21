"""Text inside pictures (a number plate, a street sign), read by Windows' own OCR engine
(Windows.Media.Ocr): on this computer, nothing to download, in the languages installed in Windows.

Where the text lives: only in ShotTag's local index (index.py, in the data folder), so you can
search for it. It is not written into the files: no standard metadata field is meant for "text
seen in the picture" (Description and Caption are yours to write, and would be overwritten or
cluttered), and number plates or addresses should not travel with every copy of a photo you share."""
import asyncio
import re
import unicodedata
from pathlib import Path

# letters OCR mixes up, folded the same way in the index and in what you search
CONFUSED = str.maketrans({"|": "l", "!": "l"})


def normalise(text):
    """Lower case, accents and punctuation away, separate words; "Ia" and "la" alike."""
    t = unicodedata.normalize("NFKD", text or "").encode("ascii", "ignore").decode("ascii")
    t = t.translate(CONFUSED).lower()
    t = re.sub(r"\bi(?=[a-z])", "l", t)              # OCR reads a lone "l" at a word's start as "I"
    t = re.sub(r"[^a-z0-9]+", " ", t)
    return re.sub(r"\s+", " ", t).strip()


async def _read(path):
    from winrt.windows.graphics.imaging import BitmapDecoder, BitmapTransform, BitmapInterpolationMode
    from winrt.windows.graphics.imaging import ExifOrientationMode, ColorManagementMode, BitmapPixelFormat, BitmapAlphaMode
    from winrt.windows.media.ocr import OcrEngine
    from winrt.windows.storage import StorageFile, FileAccessMode
    f = await StorageFile.get_file_from_path_async(str(Path(path).resolve()))
    stream = await f.open_async(FileAccessMode.READ)
    dec = await BitmapDecoder.create_async(stream)
    limit = OcrEngine.max_image_dimension
    w, h = dec.pixel_width, dec.pixel_height
    if max(w, h) > limit:
        scale = limit / max(w, h)
        tr = BitmapTransform()
        tr.scaled_width, tr.scaled_height = int(w * scale), int(h * scale)
        tr.interpolation_mode = BitmapInterpolationMode.FANT
        bmp = await dec.get_software_bitmap_transformed_async(BitmapPixelFormat.BGRA8, BitmapAlphaMode.PREMULTIPLIED,
                                                              tr, ExifOrientationMode.RESPECT_EXIF_ORIENTATION,
                                                              ColorManagementMode.DO_NOT_COLOR_MANAGE)
    else:
        bmp = await dec.get_software_bitmap_async()
    engine = OcrEngine.try_create_from_user_profile_languages()
    if engine is None:
        return ""
    res = await engine.recognize_async(bmp)
    return res.text or ""


def read_text(path):
    """The text Windows reads in a picture, or "" when there is none or it cannot be read."""
    try:
        return asyncio.run(_read(path))
    except Exception:
        return ""
