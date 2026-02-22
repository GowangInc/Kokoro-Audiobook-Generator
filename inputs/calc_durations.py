import wave
import os
import glob

BASE_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
CHAPTERS_DIR = os.path.join(BASE_DIR, "outputs", "Illumine Lingao (English Translation)", "chapters")

VOLUMES = [
    ("vol01", "Setting Sail",            0,    44),
    ("vol02", "New World",               45,   222),
    ("vol03", "New Society",             223,  558),
    ("vol04", "New Australia",           559,  780),
    ("vol05", "Entering",               781,  1223),
    ("vol06", "Conflict",               1224, 1666),
    ("vol07", "Guangzhou Governance",    1667, 2070),
    ("vol08", "Two Guangs Campaign",     2071, 2402),
    ("vol09", "Deep Cultivation",        2403, 2790),
    ("vol10", "Volume 10",              2791, 2878),
    ("vol11", "Extras",                 2879, 2882),
]

# Build index -> file mapping
files_by_index = {}
for fname in os.listdir(CHAPTERS_DIR):
    if fname.endswith(".wav") and fname.startswith("chapter_"):
        idx = int(fname.split("_")[1])
        files_by_index[idx] = os.path.join(CHAPTERS_DIR, fname)

print(f"Total WAV files found: {len(files_by_index)}")
print(f"Index range: {min(files_by_index)}-{max(files_by_index)}")
print()

def get_wav_duration(path):
    with wave.open(path, 'rb') as w:
        frames = w.getnframes()
        rate = w.getframerate()
        return frames / rate

# Table header
print(f"{'Volume':<8} {'Name':<24} {'Chapters':>8} {'Files':>6} {'Duration':>10} {'Est M4B (64k)':>14}")
print("-" * 76)

grand_total_seconds = 0
grand_total_files = 0
grand_total_size = 0

for vol_key, vol_name, start, end in VOLUMES:
    total_seconds = 0
    file_count = 0
    missing = []
    for idx in range(start, end + 1):
        if idx in files_by_index:
            dur = get_wav_duration(files_by_index[idx])
            total_seconds += dur
            file_count += 1
        else:
            missing.append(idx)

    chapter_count = end - start + 1
    # vol01 special case: index 0 (preface) merges with index 1, so display 44 chapters
    if vol_key == "vol01":
        display_chapters = 44
    else:
        display_chapters = chapter_count

    hours = int(total_seconds // 3600)
    minutes = int((total_seconds % 3600) // 60)

    # M4B size at 64kbps = 64000 bits/s = 8000 bytes/s
    size_bytes = total_seconds * 8000
    size_mb = size_bytes / (1024 * 1024)

    grand_total_seconds += total_seconds
    grand_total_files += file_count
    grand_total_size += size_mb

    print(f"{vol_key:<8} {vol_name:<24} {display_chapters:>8} {file_count:>6} {hours:>4}h {minutes:02d}m   {size_mb:>10.1f} MB")
    if missing:
        print(f"         WARNING: missing indices: {missing[:10]}{'...' if len(missing)>10 else ''}")

print("-" * 76)
gh = int(grand_total_seconds // 3600)
gm = int((grand_total_seconds % 3600) // 60)
print(f"{'TOTAL':<8} {'':<24} {'':<8} {grand_total_files:>6} {gh:>4}h {gm:02d}m   {grand_total_size:>10.1f} MB")
print(f"\nTotal duration: {grand_total_seconds:.0f} seconds = {grand_total_seconds/3600:.2f} hours")
