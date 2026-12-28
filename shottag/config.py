"""Fixed rules of the tool. Not user settings."""
from pathlib import Path
APP = "ShotTag"
VERSION = "0.7.2"

# ShotTag's mark in each file it writes (XMP-shottag:Done): the analyses the file has been through,
# each with a number raised when that analysis changes enough to be worth running again on files
# an older build already went through. "seen-1" in a file: keywords for what is seen, first kind.
# "score-2": keywords, score and suggested marks in one look ("score-1" was the score alone).
MARKS = {"dates": 1, "places": 1, "seen": 1, "score": 2, "look": 1}
EXIFTOOL_CONFIG = Path(__file__).resolve().parent / "data" / "exiftool.config"

PHOTO_EXT = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic", ".heif", ".webp", ".dng", ".cr2", ".cr3",
             ".nef", ".arw", ".orf", ".rw2", ".raf", ".gif"}
VIDEO_EXT = {".mp4", ".mov", ".m4v", ".3gp", ".avi", ".mts", ".m2ts", ".mpg", ".mpeg", ".wmv", ".mkv"}
# Videos whose container can hold a GPS position and a date written by ExifTool (QuickTime family)
VIDEO_WRITABLE = {".mp4", ".mov", ".m4v", ".3gp"}
# Photo formats ExifTool can write in place
PHOTO_WRITABLE = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".heic", ".heif", ".webp", ".dng", ".cr2", ".cr3",
                  ".nef", ".arw", ".orf", ".rw2", ".raf", ".gif"}

SIDECAR_SUFFIX = ".xmp"       # photo.jpg -> photo.jpg.xmp (digiKam, darktable, Immich)
FAVOURITE_RATING = 5

# Dates cameras fall back to when their clock was never set
CAMERA_DEFAULT_DATES = {"1970:01:01", "1980:01:01", "2000:01:01", "2001:01:01", "2002:01:01", "2004:01:01"}

READ_TAGS = ["EXIF:DateTimeOriginal", "EXIF:CreateDate", "XMP-exif:DateTimeOriginal", "XMP-photoshop:DateCreated",
             "QuickTime:CreateDate", "QuickTime:Duration", "Keys:CreationDate", "Composite:GPSLatitude", "Composite:GPSLongitude",
             "XMP-exif:GPSLatitude", "XMP-exif:GPSLongitude", "UserData:GPSCoordinates", "Keys:GPSCoordinates",
             "XMP-xmp:Rating", "XMP-iptcExt:PersonInImage", "XMP-mwg-rs:RegionInfo",
             "File:ImageWidth", "File:ImageHeight", "Composite:ImageSize", "EXIF:Orientation", "File:FileType",
             # keywords and place text, as Lightroom Classic writes them
             "IPTC:Keywords", "XMP-dc:Subject", "XMP-lr:HierarchicalSubject",
             "XMP-dc:Description", "IPTC:Caption-Abstract", "EXIF:ImageDescription",
             "IPTC:City", "XMP-photoshop:City", "IPTC:Province-State", "XMP-photoshop:State",
             "IPTC:Country-PrimaryLocationName", "XMP-photoshop:Country",
             "IPTC:Country-PrimaryLocationCode", "XMP-iptcCore:CountryCode", "IPTC:Sub-location", "XMP-iptcCore:Location",
             "IPTC:CodedCharacterSet", "IPTC:ApplicationRecordVersion",
             # which camera: only GoPro and DJI videos carry a GPS track worth reading in full
             "Make", "HandlerDescription", "CompressorName",
             "XMP-iptcExt:Event",
             # the photo's own UTC offset (+01:00): real time across time zones, for sorting
             "EXIF:OffsetTimeOriginal",
             # ShotTag's own mark: which version wrote the file, which analyses it went through
             "XMP-shottag:Version", "XMP-shottag:Done",
             # the part the picture plays (Cover, Favourite...), marked while reviewing an album
             "XMP-shottag:Role",
             # the photo's score, its four parts, its place in the album's top, and who gave them (score.py)
             "XMP-shottag:Score", "XMP-shottag:ScoreTechnique", "XMP-shottag:ScoreComposition",
             "XMP-shottag:ScorePeople", "XMP-shottag:ScoreEmotion", "XMP-shottag:ScoreBy",
             "XMP-shottag:Top", "XMP-shottag:TopBy", "XMP-shottag:Kind"]
KOFI_URL = "https://ko-fi.com/tophe323"
# Formats where ShotTag also writes the old IPTC block (keywords, place text), as Lightroom does
IPTC_EXT = {".jpg", ".jpeg", ".tif", ".tiff"}
SCAN_CHUNK = 50          # files per ExifTool call: the count on screen moves, Stop answers, a crash costs little
