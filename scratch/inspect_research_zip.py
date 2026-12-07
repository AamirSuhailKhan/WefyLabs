import zipfile
import os

zip_path = r"C:\Users\aamir\Downloads\WefyLabs-level-3 research.zip"

if not os.path.exists(zip_path):
    print("Zip not found at", zip_path)
else:
    print(f"Zip found: {zip_path} ({os.path.getsize(zip_path)} bytes)")
    with zipfile.ZipFile(zip_path, 'r') as z:
        infolist = z.infolist()
        print(f"Total entries: {len(infolist)}")
        
        # Look for markdown, text, research, pdf, docx, json
        docs = [e for e in infolist if any(e.filename.lower().endswith(ext) for ext in ['.md', '.txt', '.pdf', '.docx', '.json', '.csv'])]
        print(f"Total docs/json/text: {len(docs)}")
        
        # Check root-level entries or folders
        root_dirs = set(e.filename.split('/')[0] for e in infolist)
        print("Root directories/files in zip:", sorted(list(root_dirs))[:20])
        
        # Print top doc files
        print("\nTop documentation/research files in zip:")
        for d in sorted(docs, key=lambda x: x.file_size, reverse=True)[:40]:
            print(f"  {d.filename} ({d.file_size:,} bytes, date: {d.date_time})")

