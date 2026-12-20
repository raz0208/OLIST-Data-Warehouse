import shutil
from pathlib import Path

import kagglehub

DATA_DIR = Path(__file__).resolve().parent / "data"

# Download latest version
path = kagglehub.dataset_download("olistbr/brazilian-ecommerce")

print("Path to dataset files:", path)

# Copy the dataset into the project's data folder
shutil.copytree(path, DATA_DIR, dirs_exist_ok=True)

print("Dataset copied to:", DATA_DIR)
