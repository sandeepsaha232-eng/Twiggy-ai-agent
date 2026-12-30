"""Reproducible lightweight synthetic demo catalogue."""
from pathlib import Path
from .db import Base,engine,SessionLocal
from .seed import read_rows,replace_catalogue

DATA_DIR=Path(__file__).resolve().parent.parent/"data"

def generate():
    """Load the checked-in demo offers; startup never synthesizes extra dishes."""
    return (read_rows(DATA_DIR/"demo_restaurants.json"),
            read_rows(DATA_DIR/"demo_dishes.json"))

def main():
    Base.metadata.create_all(engine)
    with SessionLocal() as db:
        print("Synthetic demo catalogue synchronized:",replace_catalogue(db,*generate()))

if __name__=="__main__": main()
