# photo-matcher

A macOS command-line tool that finds which photos and videos exist in **both** iCloud Photos and Google Photos, which exist in **only one**, and (later) safely frees iCloud space by removing items that are already backed up in Google Photos.

## Why it's not trivial

- **No usable APIs.** iCloud Photos has no public API, so the tool reads the local Mac Photos library. Google Photos' API can no longer list your library, so the Google side comes from a **Google Takeout** export.
- **Files don't match byte for byte.** Google may re-compress uploads, so file hashes alone miss real matches.
- **Takeout is messy.** Truncated filenames, `(N)` counters that move into the JSON sidecar's name, Live Photos split into a still and a video, and filenames that bulk uploaders replaced (in one real export, 81% of files were named `2026-09-28(N).jpg`). Filenames can't be trusted, so matching relies on capture time, dimensions and image content.

## How it works

```
Mac Photos library ──► iCloud scanner ──┐
                                        ├──► matcher ──► report: in both / iCloud only / Google only
Takeout zips ───────► Takeout scanner ──┘
```

1. **Scanners** turn both libraries into one shared record type (`MediaAsset`). The Takeout scanner reads the zips in place, so a 100+ GB export doesn't need to be extracted.
2. **Matcher** (in progress), cheapest checks first:
   - **L1:** exact content hash, a definite match
   - **L2:** candidates by capture time (±2 s, timezone-aware) plus dimensions or video duration
   - **L3:** confirm candidates with a perceptual hash, so re-compressed copies still match
3. **Evaluation:** precision and recall measured on a hand-labeled sample of pairs, used to tune thresholds.

## Safety

- **Read-only.** Nothing here modifies the Photos library or the Takeout files.
- **Future deletes are guarded:** dry-run by default, explicit confirmation required, and only items with a high-confidence match on the other service are ever deleted. iCloud-only items are never touched.

## Setup

Requires macOS, Python 3.11+, and **Full Disk Access** for your terminal (System Settings → Privacy & Security), which is needed to read the Photos library.

```bash
python3 -m venv .venv
.venv/bin/pip install -e ".[dev]"
```

## Usage

```bash
# Summary of the local iCloud Photos library
.venv/bin/photo-matcher icloud summary

# Summary of a Google Takeout export (folder containing takeout-*.zip)
.venv/bin/photo-matcher takeout summary ~/path/to/takeout-folder

# Tests
.venv/bin/pytest
```

## Status

- [x] iCloud scanner (osxphotos)
- [x] Takeout scanner: sidecar pairing, reads zips in place
- [ ] Image dimensions, video duration, Live Photo joining
- [ ] Matching engine (L1 / L2 / L3)
- [ ] Report (CSV / JSON) and hash cache
- [ ] Precision / recall evaluation
- [ ] Safe delete from iCloud, Mac app
