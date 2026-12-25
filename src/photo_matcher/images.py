"""Small JPEG thumbnails for side-by-side review. macOS only (ImageIO + PhotoKit). Read-only."""

from __future__ import annotations

import Photos
import Quartz
from Foundation import NSData, NSMutableData


def thumbnail_jpeg(data: bytes, max_px: int = 512) -> bytes | None:
    """Rotated, downscaled JPEG from any image macOS can read (HEIC, JPEG, PNG...). None if unreadable."""
    src = Quartz.CGImageSourceCreateWithData(NSData.dataWithBytes_length_(data, len(data)), None)
    if src is None:
        return None
    image = Quartz.CGImageSourceCreateThumbnailAtIndex(src, 0, {
        Quartz.kCGImageSourceCreateThumbnailFromImageAlways: True,
        Quartz.kCGImageSourceThumbnailMaxPixelSize: max_px,
        Quartz.kCGImageSourceCreateThumbnailWithTransform: True,  # apply EXIF rotation
    })
    if image is None:
        return None
    out = NSMutableData.data()
    dest = Quartz.CGImageDestinationCreateWithData(out, "public.jpeg", 1, None)
    Quartz.CGImageDestinationAddImage(dest, image, {Quartz.kCGImageDestinationLossyCompressionQuality: 0.8})
    Quartz.CGImageDestinationFinalize(dest)
    return bytes(out)


def icloud_image_data(uuid: str) -> bytes | None:
    """The photo's current image data via PhotoKit. Downloads from iCloud when not on this Mac (~20 s)."""
    assets = Photos.PHAsset.fetchAssetsWithLocalIdentifiers_options_([f"{uuid}/L0/001"], None)
    if not assets.count():
        return None
    opts = Photos.PHImageRequestOptions.alloc().init()
    opts.setSynchronous_(True)
    opts.setNetworkAccessAllowed_(True)
    out = {}

    def handler(data, _uti, _orientation, _info):
        out["data"] = data

    Photos.PHImageManager.defaultManager().requestImageDataAndOrientationForAsset_options_resultHandler_(
        assets.firstObject(), opts, handler
    )
    return bytes(out["data"]) if out.get("data") else None
