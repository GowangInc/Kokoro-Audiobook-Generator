import os
import re
import shutil
import time
import subprocess
import torch
import soundfile as sf
import nltk
from pypdf import PdfReader
from kokoro import KPipeline
from tqdm import tqdm
from PIL import Image
import io
import ebooklib
from ebooklib import epub
from bs4 import BeautifulSoup
import warnings

# Suppress ebooklib warnings about future changes
warnings.filterwarnings('ignore', category=UserWarning, module='ebooklib')
warnings.filterwarnings('ignore', category=FutureWarning, module='ebooklib')

# Ensure NLTK data is present
try:
    nltk.data.find('tokenizers/punkt_tab')
except LookupError:
    print("⬇️  Downloading NLTK tokenizer data...")
    nltk.download('punkt_tab')
    nltk.download('punkt')

# --- Configuration ---
INPUT_FOLDER = "./inputs"
OUTPUT_FOLDER = "./outputs"       
COMPLETED_FOLDER = "./completed"  
DRIVE_FOLDER = os.environ.get("DRIVE_FOLDER")  # e.g., r"F:\My Drive\books" 

MAX_CHUNK_CHARS = 450 
VOICE_NAME = "am_michael" 
SAMPLE_RATE = 24000
BITRATE = "128k" 

def check_hardware():
    print("--------------------------------------------------")
    if torch.cuda.is_available():
        print(f"✅ Hardware: ENABLED ({torch.cuda.get_device_name(0)})")
    else:
        print("⚠️  Hardware: DISABLED (Running on CPU)")
    
    if shutil.which("ffmpeg"):
        print("✅ FFmpeg: DETECTED")
    else:
        print("❌ FFmpeg: NOT FOUND. Please install it via 'winget install Gyan.FFmpeg'")
    print("--------------------------------------------------\n")

def extract_text_from_pdf(pdf_path):
    print(f"📄 Reading PDF: {os.path.basename(pdf_path)}")
    reader = PdfReader(pdf_path)
    full_text = ""
    for page in reader.pages:
        text = page.extract_text()
        if text:
            full_text += text + "\n"
    print(f"   └── Extracted {len(full_text)} characters.")
    # Return as a single chapter for now
    return [("Full Text", full_text)]

def extract_text_from_epub(epub_path):
    print(f"📖 Reading EPUB: {os.path.basename(epub_path)}")
    try:
        book = epub.read_epub(epub_path)
        chapters = []
        
        # Iterate through items
        for item in book.get_items():
            if item.get_type() == ebooklib.ITEM_DOCUMENT:
                # Extract HTML content
                soup = BeautifulSoup(item.get_content(), 'html.parser')
                
                # Try to find a title
                title = item.get_name()
                h1 = soup.find('h1')
                if h1:
                    title = h1.get_text().strip()
                elif soup.find('h2'):
                    title = soup.find('h2').get_text().strip()
                elif soup.title:
                    title = soup.title.get_text().strip()

                # Extract text using get_text with separator to avoid merging words
                text = soup.get_text(separator=' ', strip=True)
                
                if text:
                    chapters.append((title, text))
                    
        total_chars = sum(len(c[1]) for c in chapters)
        print(f"   └── Extracted {len(chapters)} chapters ({total_chars} characters).")
        return chapters
    except Exception as e:
        print(f"❌ Error reading EPUB: {e}")
        return []


def extract_cover_image(pdf_path, output_dir):
    """
    Extracts the largest image from the first page, ensures even dimensions,
    and saves as JPG.
    """
    print("🖼️  Looking for cover art...")
    try:
        reader = PdfReader(pdf_path)
        if len(reader.pages) > 0:
            first_page = reader.pages[0]
            
            # Get all images on the first page
            images = first_page.images
            
            if not images:
                print("   └── No images found on the first page.")
                return None

            best_image = None
            max_area = 0

            # Iterate to find the largest image (Subject)
            for img_file_obj in images:
                try:
                    data = img_file_obj.data
                    img = Image.open(io.BytesIO(data))
                    width, height = img.size
                    area = width * height
                    
                    if area > max_area:
                        max_area = area
                        best_image = img
                except Exception:
                    continue

            if best_image:
                # --- Ensure Even Dimensions for FFmpeg ---
                w, h = best_image.size
                new_w = w if w % 2 == 0 else w - 1
                new_h = h if h % 2 == 0 else h - 1
                
                if new_w != w or new_h != h:
                    best_image = best_image.resize((new_w, new_h), Image.Resampling.LANCZOS)
                
                cover_path = os.path.join(output_dir, "cover.jpg")
                best_image.convert("RGB").save(cover_path, "JPEG")
                
                print(f"   └── Found best cover art ({new_w}x{new_h}). Saved to temporary file.")
                return cover_path

    except Exception as e:
        print(f"   ⚠️ Could not extract cover: {e}")
    
    print("   └── No usable cover image found on first page.")
    return None

def extract_cover_from_epub(epub_path, output_dir):
    """
    Extracts the cover image from an EPUB file.
    """
    print("🖼️  Looking for EPUB cover art...")
    try:
        book = epub.read_epub(epub_path)
        cover_item = None
        
        # Method 1: Check metadata for cover
        # (This is often not reliable in ebooklib, but worth a try)
        
        # Method 2: Iterate through items looking for cover
        # Common IDs for covers or items marked as cover
        
        # Try to find cover image specifically
        images = list(book.get_items_of_type(ebooklib.ITEM_IMAGE))
        
        # Simple heuristic: largest image is often the cover
        best_image = None
        max_area = 0
        
        for img_item in images:
            try:
                data = img_item.get_content()
                img = Image.open(io.BytesIO(data))
                width, height = img.size
                area = width * height
                
                # Check aspect ratio - covers are usually taller than wide
                # but valid covers can be anything. Area is a good proxy.
                if area > max_area:
                    max_area = area
                    best_image = img
            except Exception:
                continue
                
        if best_image:
             # --- Ensure Even Dimensions for FFmpeg ---
            w, h = best_image.size
            new_w = w if w % 2 == 0 else w - 1
            new_h = h if h % 2 == 0 else h - 1
            
            if new_w != w or new_h != h:
                best_image = best_image.resize((new_w, new_h), Image.Resampling.LANCZOS)
            
            cover_path = os.path.join(output_dir, "cover.jpg")
            best_image.convert("RGB").save(cover_path, "JPEG")
            
            print(f"   └── Found best cover art ({new_w}x{new_h}). Saved to temporary file.")
            return cover_path
            
    except Exception as e:
        print(f"   ⚠️ Could not extract EPUB cover: {e}")
        
    print("   └── No usable cover image found in EPUB.")
    return None


def clean_text(text):
    # print("🧹 Cleaning text artifacts...")
    text = re.sub(r'(\w+)-\n(\w+)', r'\1\2', text)
    text = re.sub(r'(?<!\n)\n(?=[a-z])', ' ', text)
    text = re.sub(r'\s+', ' ', text).strip()
    return text

def chunk_text(text, max_chars=450):
    # print("✂️  Chunking text...")
    sentences = nltk.sent_tokenize(text)
    chunks = []
    current_chunk = ""
    for sentence in sentences:
        if len(current_chunk) + len(sentence) + 1 < max_chars:
            current_chunk += sentence + " "
        else:
            if current_chunk: chunks.append(current_chunk.strip())
            current_chunk = sentence + " "
    if current_chunk: chunks.append(current_chunk.strip())
    # print(f"   └── Created {len(chunks)} chunks.")
    return chunks

def generate_audiobook(input_filename, pipeline):
    start_time = time.time()
    input_path = os.path.join(INPUT_FOLDER, input_filename)
    base_name = os.path.splitext(input_filename)[0]
    ext = os.path.splitext(input_filename)[1].lower()
    
    # Paths
    temp_dir = os.path.join(OUTPUT_FOLDER, base_name)
    chapters_dir = os.path.join(temp_dir, "chapters")
    os.makedirs(chapters_dir, exist_ok=True)
    
    final_dir = os.path.join(COMPLETED_FOLDER, base_name)
    
    m4b_path = os.path.join(temp_dir, f"{base_name}.m4b")
    metadata_path = os.path.join(temp_dir, "ffmetadata.txt")
    file_list_path = os.path.join(temp_dir, "files.txt")
    
    print(f"\n📚 STARTING: {base_name}")
    
    # 1. Extract Info
    print("   Test extracting info...")
    if ext == '.pdf':
        cover_image_path = extract_cover_image(input_path, temp_dir)
        chapters = extract_text_from_pdf(input_path)
    elif ext == '.epub':
        cover_image_path = extract_cover_from_epub(input_path, temp_dir)
        chapters = extract_text_from_epub(input_path)
    else:
        print(f"❌ Unsupported file format: {ext}")
        return

    if not chapters:
        print("❌ No text extracted.")
        return

    # 2. Synthesize
    print("🎙️  Synthesizing Audio...")
    chapter_metadata = [] # List of (title, start_ms, end_ms)
    chapter_files = []
    
    current_time_ms = 0
    
    # Enumerate to keep order
    for i, (title, text) in enumerate(chapters):
        if not text.strip(): continue
        
        # Sanitize title for filename
        safe_title = "".join([c for c in title if c.isalpha() or c.isdigit() or c==' ']).rstrip()
        chapter_filename = f"chapter_{i:03d}_{safe_title}.wav"
        chapter_path = os.path.join(chapters_dir, chapter_filename)
        
        duration_ms = 0
        
        # Check if already exists (Resume capability)
        if os.path.exists(chapter_path):
            try:
                # Get duration from file
                f = sf.SoundFile(chapter_path)
                duration_sec = f.frames / f.samplerate
                duration_ms = int(duration_sec * 1000)
                f.close()
                print(f"   ⏩ Skipping existing chapter: {title}")
            except Exception as e:
                print(f"   ⚠️ Corrupt chapter file {chapter_filename}, re-generating. Error: {e}")
                os.remove(chapter_path)
        
        # If not exists (or corrupted), synthesize
        if not os.path.exists(chapter_path):
            print(f"   Morphing chapter: {title}")
            cleaned_text = clean_text(text)
            chunks = chunk_text(cleaned_text, MAX_CHUNK_CHARS)
            
            chapter_audio = []
            
            with tqdm(total=len(chunks), unit="chunk", desc=f"   Processing", leave=False) as pbar:
                for chunk in chunks:
                    for _, _, audio in pipeline(chunk, voice=VOICE_NAME, speed=1.0, split_pattern=r'NOMATCH'):
                        chapter_audio.append(audio)
                    pbar.update(1)
            
            if chapter_audio:
                chapter_tensor = torch.cat(chapter_audio, dim=0)
                sf.write(chapter_path, chapter_tensor.cpu().numpy(), SAMPLE_RATE)
                
                duration_sec = chapter_tensor.shape[0] / SAMPLE_RATE
                duration_ms = int(duration_sec * 1000)
            else:
                print(f"   ⚠️ Empty audio for chapter: {title}")
        
        # Add to metadata if we have a valid chapter file (either existed or just created)
        if os.path.exists(chapter_path):
            start_ms = current_time_ms
            end_ms = current_time_ms + duration_ms
            chapter_metadata.append((title, start_ms, end_ms))
            current_time_ms = end_ms
            chapter_files.append(chapter_path)

    if not chapter_files:
        print("❌ No audio generated.")
        return

    # Write metadata file
    print("📝 Generating metadata...")
    with open(metadata_path, 'w', encoding='utf-8') as f:
        f.write(";FFMETADATA1\n")
        for title, start, end in chapter_metadata:
            f.write("[CHAPTER]\n")
            f.write("TIMEBASE=1/1000\n")
            f.write(f"START={start}\n")
            f.write(f"END={end}\n")
            f.write(f"title={title}\n")
            
    # Write concat list file
    with open(file_list_path, 'w', encoding='utf-8') as f:
        for wav_file in chapter_files:
            # Escape paths for FFmpeg concat: https://ffmpeg.org/ffmpeg-utils.html#Quoting-and-escaping
            # Windows paths with backslashes need care. Python's abspath uses backslashes on Windows.
            # FFmpeg concat file handles backslashes if escaped, or forward slashes.
            # Safest is to use forward slashes.
            abs_path = os.path.abspath(wav_file).replace('\\', '/')
            f.write(f"file '{abs_path}'\n")

    # 3. Encode M4B
    print("🎵 Encoding to M4B (AAC) with FFmpeg...")
    
    cmd = [
        "ffmpeg", "-y",
        "-f", "concat",
        "-safe", "0",
        "-i", file_list_path,
        "-i", metadata_path, 
        "-map_metadata", "1", 
    ]
    
    if cover_image_path:
        cmd.extend([
            "-i", cover_image_path,
            "-map", "0:a",
            "-map", "2:v",              
            "-c:v", "mjpeg",            
            "-pix_fmt", "yuvj420p",     
            "-disposition:v", "attached_pic",
        ])
    else:
        cmd.extend(["-map", "0:a"]) 
    
    cmd.extend([
        "-c:a", "aac",
        "-b:a", BITRATE,
        "-metadata", f"title={base_name}",
        m4b_path
    ])
    
    # Run FFmpeg
    # Use utf-8 explicitly and replace errors to prevent crashing on special chars in logs
    result = subprocess.run(cmd, capture_output=True, text=True, encoding='utf-8', errors='replace')
    
    if result.returncode != 0:
        print(f"❌ FFmpeg conversion failed (Exit Code: {result.returncode})")
        print("--- FFmpeg Error Log ---")
        if result.stderr:
            print('\n'.join(result.stderr.splitlines()[-15:]))
        else:
            print("No error log captured.")
        print("------------------------")
        return

    print("   └── M4B created successfully.")

    # 4. Move to Final Locations
    print("📦 Archiving...")
    if os.path.exists(final_dir): shutil.rmtree(final_dir)
    os.makedirs(final_dir)
    
    final_m4b = os.path.join(final_dir, f"{base_name}.m4b")
    shutil.move(m4b_path, final_m4b)
    shutil.move(input_path, os.path.join(final_dir, input_filename))
    
    if os.path.exists(DRIVE_FOLDER):
        print(f"☁️  Copying to Drive: {DRIVE_FOLDER}")
        try:
            shutil.copy2(final_m4b, os.path.join(DRIVE_FOLDER, f"{base_name}.m4b"))
            print("   └── Copy successful.")
        except Exception as e:
            print(f"   ❌ Drive copy failed: {e}")
    
    # Cleanup
    if os.path.exists(temp_dir):
        try:
            shutil.rmtree(temp_dir) 
        except:
            pass

    print(f"✨ DONE: {base_name} ({time.time()-start_time:.1f}s)")

def main():
    check_hardware()
    for folder in [INPUT_FOLDER, OUTPUT_FOLDER, COMPLETED_FOLDER]:
        os.makedirs(folder, exist_ok=True)

    input_files = [f for f in os.listdir(INPUT_FOLDER) if f.lower().endswith(('.pdf', '.epub'))]
    if not input_files:
        print("⚠️  No supported files (PDF/EPUB) found in ./inputs")
        return

    print("🤖 Loading Kokoro Model...")
    pipeline = KPipeline(lang_code='a', device='cuda' if torch.cuda.is_available() else 'cpu')

    for input_file in input_files:
        generate_audiobook(input_file, pipeline)
        print("-" * 50)

if __name__ == "__main__":
    main()