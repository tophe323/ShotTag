"""Fixed rules of the tool. Not user settings."""
APP = "ShotTag"
VERSION = "0.2.0"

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
             "QuickTime:CreateDate", "Keys:CreationDate", "Composite:GPSLatitude", "Composite:GPSLongitude",
             "XMP-exif:GPSLatitude", "XMP-exif:GPSLongitude", "UserData:GPSCoordinates", "Keys:GPSCoordinates",
             "XMP-xmp:Rating", "XMP-iptcExt:PersonInImage", "XMP-mwg-rs:RegionInfo",
             "File:ImageWidth", "File:ImageHeight", "Composite:ImageSize", "EXIF:Orientation", "File:FileType",
             # keywords and place text, as Lightroom Classic writes them
             "IPTC:Keywords", "XMP-dc:Subject", "XMP-lr:HierarchicalSubject",
             "IPTC:City", "XMP-photoshop:City", "IPTC:Province-State", "XMP-photoshop:State",
             "IPTC:Country-PrimaryLocationName", "XMP-photoshop:Country",
             "IPTC:Country-PrimaryLocationCode", "XMP-iptcCore:CountryCode", "IPTC:Sub-location", "XMP-iptcCore:Location",
             "IPTC:CodedCharacterSet", "IPTC:ApplicationRecordVersion",
             # which camera: only GoPro and DJI videos carry a GPS track worth reading in full
             "Make", "HandlerDescription", "CompressorName",
             "XMP-iptcExt:Event",
             # the photo's own UTC offset (+01:00): real time across time zones, for sorting
             "EXIF:OffsetTimeOriginal"]
# Formats where ShotTag also writes the old IPTC block (keywords, place text), as Lightroom does
IPTC_EXT = {".jpg", ".jpeg", ".tif", ".tiff"}
SCAN_CHUNK = 250
