
import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).parent / "app"))

from database import engine

try:
    with engine.connect() as connection:
        print("PostgreSQL connected successfully!")
except Exception as e:
    print("Connection failed:", e)


