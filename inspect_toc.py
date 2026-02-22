from ebooklib import epub
import sys

# Helper script to inspect EPUB table of contents.
# Modify the path below to point to your EPUB file.

def print_toc(toc, level=0):
    for item in toc:
        if isinstance(item, tuple):
            section, children = item
            print(f"{'  ' * level}Volume/Section: {section.title}")
            print_toc(children, level + 1)
        elif isinstance(item, epub.Link):
            print(f"{'  ' * level}Chapter: {item.title} -> {item.href}")
        elif isinstance(item, epub.Section):
            print(f"{'  ' * level}Section: {item.title}")
        else:
            print(f"{'  ' * level}Unknown: {item}")

try:
    book = epub.read_epub('inputs/Illumine Lingao (English Translation).epub')
    print("--- TOC START ---")
    print_toc(book.toc)
    print("--- TOC END ---")
except Exception as e:
    print(f"Error reading EPUB: {e}")
