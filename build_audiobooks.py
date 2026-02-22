#!/usr/bin/env python3
"""
Build per-volume M4B audiobooks from chapter WAV files for Illumine Lingao.

NOTE: This script is configured specifically for the "Illumine Lingao" series structure.
It serves as an example of how to combine generated chapters into volumes.
You will need to modify the VOLUMES list and paths for your own books.

Combines WAV chapters into M4B audiobooks with:
- Proper chapter markers
- Metadata (title, author, album, track/disc numbers, genre)
- Cover art (lingao.jpg)
- Preface merged with Chapter 1 in Volume 1
- Parallel processing across volumes (default: 4 workers)
- Uses ffmpeg concat demuxer to avoid WAV 4GB size limit
"""

import os
import re
import wave
import subprocess
import sys
import time
from pathlib import Path
from concurrent.futures import ProcessPoolExecutor, as_completed

# --- Configuration ---

BASE_DIR = Path(__file__).parent.resolve()
OUTPUT_BASE = BASE_DIR / "outputs" / "Illumine Lingao (English Translation)"
CHAPTERS_DIR = OUTPUT_BASE / "chapters"
COVER_IMAGE = OUTPUT_BASE / "lingao.jpg"
AUDIOBOOKS_DIR = OUTPUT_BASE / "audiobooks"

BOOK_TITLE = "Illumine Lingao"
BOOK_AUTHOR = "Blowing Past the Ear (吹牛者)"
BOOK_GENRE = "Audiobook"
BOOK_DATE = "2025"

MAX_WORKERS = 4  # parallel volume builds (tuned for 6-core i5-10600K)

# Volume definitions: (key, display_name, start_file_index, end_file_index)
# File indices correspond to chapter_NNN prefix in WAV filenames.
VOLUMES = [
    ("vol01", "Setting Sail",           0,    44),
    ("vol02", "New World",              45,   222),
    ("vol03", "New Society",            223,  558),
    ("vol04", "New Australia",          559,  780),
    ("vol05", "Entering",              781,  1223),
    ("vol06", "Conflict",             1224,  1666),
    ("vol07", "Guangzhou Governance",  1667,  2070),
    ("vol08", "Two Guangs Campaign",   2071,  2402),
    ("vol09", "Deep Cultivation",      2403,  2790),
    ("vol10", "Volume 10",             2791,  2878),
    ("extras", "Extras",               2879,  2882),
]


def find_wav_files():
    """Build a dict mapping file index (int) -> full path for all chapter WAVs."""
    wav_map = {}
    for fname in os.listdir(CHAPTERS_DIR):
        if not fname.endswith(".wav"):
            continue
        m = re.match(r"chapter_(\d+)_(.+)\.wav", fname)
        if m:
            idx = int(m.group(1))
            wav_map[idx] = CHAPTERS_DIR / fname
    return wav_map


def get_chapter_title(filepath):
    """Extract the human-readable chapter title from the filename."""
    fname = Path(filepath).stem
    title = re.sub(r"^chapter_\d+_", "", fname)
    return title


def get_wav_duration(filepath):
    """Return duration in seconds for a WAV file."""
    with wave.open(str(filepath), "rb") as w:
        return w.getnframes() / float(w.getframerate())


def get_wav_params(filepath):
    """Return (channels, sampwidth, framerate) for a WAV file."""
    with wave.open(str(filepath), "rb") as w:
        return w.getnchannels(), w.getsampwidth(), w.getframerate()


def concatenate_wavs_small(wav_paths, output_path):
    """Concatenate a small number of WAV files (e.g. preface + ch1). For small merges only."""
    if not wav_paths:
        return
    params = get_wav_params(wav_paths[0])
    with wave.open(str(output_path), "wb") as out:
        out.setnchannels(params[0])
        out.setsampwidth(params[1])
        out.setframerate(params[2])
        for p in wav_paths:
            with wave.open(str(p), "rb") as inp:
                out.writeframes(inp.readframes(inp.getnframes()))


def build_volume(vol_key, vol_name, start_idx, end_idx, disc_number, total_discs, wav_map):
    """Build a single M4B audiobook for one volume. Designed to run in a worker process."""
    t0 = time.time()
    album_title = f"{BOOK_TITLE} - {vol_name}"
    if vol_key == "extras":
        filename = f"{BOOK_TITLE} - Extras.m4b"
    else:
        vol_num = int(vol_key.replace("vol", ""))
        filename = f"{BOOK_TITLE} - Vol. {vol_num:02d} - {vol_name}.m4b"
    output_file = AUDIOBOOKS_DIR / filename
    label = f"[{vol_key}]"

    print(f"{label} Starting: {album_title} (indices {start_idx}-{end_idx})", flush=True)

    # Gather chapter files in order
    indices = list(range(start_idx, end_idx + 1))
    missing = [i for i in indices if i not in wav_map]
    if missing:
        print(f"{label} WARNING: Missing WAV files for {len(missing)} indices", flush=True)
        indices = [i for i in indices if i in wav_map]

    if not indices:
        print(f"{label} SKIPPING: No WAV files found.", flush=True)
        return vol_key, False, 0

    # Use a per-volume temp directory so parallel builds don't collide
    tmp_dir = AUDIOBOOKS_DIR / f".tmp_{vol_key}"
    tmp_dir.mkdir(parents=True, exist_ok=True)

    try:
        # For Volume 1: combine preface (index 0) with chapter 1 (index 1)
        if start_idx == 0:
            print(f"{label} Merging Preface with Chapter 1...", flush=True)
            merged_path = tmp_dir / "merged_preface_ch1.wav"
            concatenate_wavs_small([wav_map[0], wav_map[1]], merged_path)

            chapters = [{
                "path": merged_path,
                "title": "Prologue & Chapter 1 - The Wormhole Descends",
                "duration": get_wav_duration(merged_path),
            }]
            for idx in indices[2:]:
                chapters.append({
                    "path": wav_map[idx],
                    "title": get_chapter_title(wav_map[idx]),
                    "duration": get_wav_duration(wav_map[idx]),
                })
        else:
            chapters = []
            for idx in indices:
                chapters.append({
                    "path": wav_map[idx],
                    "title": get_chapter_title(wav_map[idx]),
                    "duration": get_wav_duration(wav_map[idx]),
                })

        total_chapters = len(chapters)
        total_duration = sum(ch["duration"] for ch in chapters)
        print(f"{label} {total_chapters} chapters, {total_duration/3600:.1f} hours", flush=True)

        # Build ffmpeg concat list (uses concat demuxer - no intermediate combined WAV needed)
        concat_file = tmp_dir / f"{vol_key}_concat.txt"
        with open(concat_file, "w", encoding="utf-8") as f:
            for ch in chapters:
                # ffmpeg concat demuxer needs forward slashes and escaped quotes
                escaped = str(ch["path"]).replace("\\", "/").replace("'", "'\\''")
                f.write(f"file '{escaped}'\n")

        # Build ffmpeg metadata file with chapter markers
        metadata_file = tmp_dir / f"{vol_key}_metadata.txt"
        with open(metadata_file, "w", encoding="utf-8") as f:
            f.write(";FFMETADATA1\n")
            f.write(f"title={album_title}\n")
            f.write(f"artist={BOOK_AUTHOR}\n")
            f.write(f"album_artist={BOOK_AUTHOR}\n")
            f.write(f"album={BOOK_TITLE}\n")
            f.write(f"genre={BOOK_GENRE}\n")
            f.write(f"date={BOOK_DATE}\n")
            f.write(f"disc={disc_number}/{total_discs}\n")
            f.write(f"track={disc_number}/{total_discs}\n")
            if vol_key == "extras":
                f.write(f"comment=Extras and bonus content\n")
            else:
                vol_num = int(vol_key.replace("vol", ""))
                f.write(f"comment=Volume {vol_num} of {total_discs}\n")
                f.write(f"sort_name={vol_num:02d} {vol_name}\n")
                f.write(f"sort_album={BOOK_TITLE}\n")
                f.write(f"sort_album_artist={BOOK_AUTHOR}\n")
            f.write("\n")

            time_ms = 0
            for ch in chapters:
                start_ms = int(time_ms * 1000)
                end_ms = int((time_ms + ch["duration"]) * 1000)
                f.write("[CHAPTER]\n")
                f.write("TIMEBASE=1/1000\n")
                f.write(f"START={start_ms}\n")
                f.write(f"END={end_ms}\n")
                f.write(f"title={ch['title']}\n")
                f.write("\n")
                time_ms += ch["duration"]

        # Encode directly from concat list to M4B (no intermediate giant WAV)
        print(f"{label} Encoding to M4B (AAC)...", flush=True)
        cmd = [
            "ffmpeg", "-y",
            "-f", "concat",
            "-safe", "0",
            "-i", str(concat_file),
            "-i", str(metadata_file),
            "-i", str(COVER_IMAGE),
            "-map", "0:a",
            "-map_metadata", "1",
            "-map", "2:v",
            "-c:a", "aac",
            "-b:a", "64k",
            "-ar", "22050",
            "-ac", "1",
            "-c:v", "mjpeg",
            "-disposition:v", "attached_pic",
            "-f", "mp4",
            str(output_file),
        ]

        result = subprocess.run(cmd, capture_output=True)
        if result.returncode != 0:
            stderr_text = result.stderr.decode("utf-8", errors="replace")
            print(f"{label} ERROR: ffmpeg failed!\n{stderr_text[-2000:]}", flush=True)
            return vol_key, False, time.time() - t0

        size_mb = output_file.stat().st_size / (1024 * 1024)
        elapsed = time.time() - t0
        print(f"{label} Done: {output_file.name} ({size_mb:.1f} MB) in {elapsed/60:.1f} min", flush=True)
        return vol_key, True, elapsed

    finally:
        # Clean up temp directory
        import shutil
        shutil.rmtree(tmp_dir, ignore_errors=True)


def main():
    t_start = time.time()
    print(f"Illumine Lingao - Audiobook Builder (parallel, {MAX_WORKERS} workers)")
    print(f"=====================================================================")

    if not CHAPTERS_DIR.exists():
        print(f"ERROR: Chapters directory not found: {CHAPTERS_DIR}")
        sys.exit(1)
    if not COVER_IMAGE.exists():
        print(f"ERROR: Cover image not found: {COVER_IMAGE}")
        sys.exit(1)

    AUDIOBOOKS_DIR.mkdir(parents=True, exist_ok=True)

    wav_map = find_wav_files()
    print(f"Found {len(wav_map)} WAV chapter files")

    # Allow building a single volume via command-line argument
    build_only = None
    if len(sys.argv) > 1:
        build_only = sys.argv[1]
        print(f"Building only: {build_only}")

    total_discs = len([v for v in VOLUMES if v[0] != "extras"])

    # Build list of jobs
    jobs = []
    for i, (vol_key, vol_name, start_idx, end_idx) in enumerate(VOLUMES):
        if build_only and vol_key != build_only:
            continue
        disc_num = i + 1 if vol_key != "extras" else 0
        jobs.append((vol_key, vol_name, start_idx, end_idx, disc_num, total_discs))

    print(f"\nBuilding {len(jobs)} volumes with {MAX_WORKERS} parallel workers...\n")

    built = 0
    failed = 0
    results = {}

    with ProcessPoolExecutor(max_workers=MAX_WORKERS) as executor:
        futures = {}
        for vol_key, vol_name, start_idx, end_idx, disc_num, td in jobs:
            future = executor.submit(
                build_volume, vol_key, vol_name, start_idx, end_idx, disc_num, td, wav_map
            )
            futures[future] = vol_key

        for future in as_completed(futures):
            vol_key = futures[future]
            try:
                vk, success, elapsed = future.result()
                results[vk] = (success, elapsed)
                if success:
                    built += 1
                else:
                    failed += 1
            except Exception as e:
                print(f"[{vol_key}] EXCEPTION: {e}", flush=True)
                results[vol_key] = (False, 0)
                failed += 1

    total_elapsed = time.time() - t_start
    print(f"\n{'='*60}")
    print(f"Complete: {built} audiobooks built, {failed} failed")
    print(f"Total time: {total_elapsed/60:.1f} minutes ({total_elapsed/3600:.1f} hours)")
    print(f"Output: {AUDIOBOOKS_DIR}")

    # Summary table
    print(f"\n{'Volume':<12} {'Status':<8} {'Time':>10}")
    print(f"{'-'*12} {'-'*8} {'-'*10}")
    for vol_key, vol_name, *_ in VOLUMES:
        if vol_key in results:
            success, elapsed = results[vol_key]
            status = "OK" if success else "FAILED"
            print(f"{vol_key:<12} {status:<8} {elapsed/60:>8.1f} min")


if __name__ == "__main__":
    main()
