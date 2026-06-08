import os
import shutil

workspace = "D:/Subhan/IST/4th semester/Advance DB Lab/Project/Project files/final project"
src_dir = os.path.join(workspace, "images")
dest_dir = os.path.join(workspace, "static", "images")

# Create directories
os.makedirs(dest_dir, exist_ok=True)
os.makedirs(os.path.join(workspace, "templates"), exist_ok=True)

# Copy files
if os.path.exists(src_dir):
    files = os.listdir(src_dir)
    copied = 0
    for f in files:
        src_file = os.path.join(src_dir, f)
        dest_file = os.path.join(dest_dir, f)
        if os.path.isfile(src_file):
            shutil.copy2(src_file, dest_file)
            copied += 1
    print(f"Copied {copied} files to static/images")
else:
    print("Source images directory not found!")
