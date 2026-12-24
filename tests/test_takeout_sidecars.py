from photo_matcher.takeout.sidecars import pair_sidecars

D = "Takeout/Google Photos/Photos from 2026/"


def pairs(*names):
    return pair_sidecars(D + n for n in names)


def test_plain():
    p = pairs("IMG_1.HEIC", "IMG_1.HEIC.supplemental-metadata.json")
    assert p == {D + "IMG_1.HEIC": D + "IMG_1.HEIC.supplemental-metadata.json"}


def test_dup_suffix_moves_before_json():
    p = pairs("2026-09-28(4).jpg", "2026-09-28.jpg.supplemental-metadata(4).json")
    assert p[D + "2026-09-28(4).jpg"] == D + "2026-09-28.jpg.supplemental-metadata(4).json"


def test_same_counter_different_extension_are_different_photos():
    p = pairs(
        "2026-09-28(4).jpg", "2026-09-28.jpg.supplemental-metadata(4).json",
        "2026-09-28(4).heic", "2026-09-28.heic.supplemental-metadata(4).json",
    )
    assert p[D + "2026-09-28(4).heic"] == D + "2026-09-28.heic.supplemental-metadata(4).json"


def test_truncated_long_name():
    name = "Screenshot_2025-10-20_at_3.14.15_PM_long_name.png"  # name + suffix > 46 chars
    sidecar = (name + ".supplemental-metadata")[:46] + ".json"
    assert pairs(name, sidecar)[D + name] == D + sidecar


def test_edited_uses_original_sidecar():
    p = pairs("IMG_2.jpg", "IMG_2-edited.jpg", "IMG_2.jpg.supplemental-metadata.json")
    assert p[D + "IMG_2-edited.jpg"] == D + "IMG_2.jpg.supplemental-metadata.json"


def test_live_photo_video_uses_still_sidecar():
    p = pairs("IMG_3.HEIC", "IMG_3.MP4", "IMG_3.HEIC.supplemental-metadata.json")
    assert p[D + "IMG_3.MP4"] == D + "IMG_3.HEIC.supplemental-metadata.json"


def test_video_with_own_sidecar_keeps_it():
    p = pairs("IMG_4.HEIC", "IMG_4.MOV", "IMG_4.HEIC.supplemental-metadata.json", "IMG_4.MOV.supplemental-metadata.json")
    assert p[D + "IMG_4.MOV"] == D + "IMG_4.MOV.supplemental-metadata.json"


def test_live_half_ignores_png_with_same_name():
    p = pairs("IMG_6.HEIC", "IMG_6.PNG", "IMG_6.MP4",
              "IMG_6.HEIC.supplemental-metadata.json", "IMG_6.PNG.supplemental-metadata.json")
    assert p[D + "IMG_6.MP4"] == D + "IMG_6.HEIC.supplemental-metadata.json"


def test_ambiguous_live_half_is_not_guessed():
    p = pairs("X.jpg", "X.jpg.supplemental-metadata.json", "X.heic", "X.heic.supplemental-metadata.json", "X.mp4")
    assert p[D + "X.mp4"] is None


def test_counter_names_are_not_paired_by_name():
    # (N) counters run per extension, so X(4).mp4 is unrelated to X(4).heic
    p = pairs("X(4).heic", "X.heic.supplemental-metadata(4).json", "X(4).mp4")
    assert p[D + "X(4).mp4"] is None


def test_missing_sidecar_and_no_extension():
    assert pairs("orphan.jpg", "noext") == {D + "orphan.jpg": None, D + "noext": None}


def test_sidecar_in_other_folder_does_not_match():
    p = pair_sidecars(["A/IMG_5.jpg", "B/IMG_5.jpg.supplemental-metadata.json"])
    assert p["A/IMG_5.jpg"] is None
