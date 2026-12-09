"""python tools/seed_demo_data.py [--clear]   -> add/remove synthetic DEMO-* sessions."""
import sys
from pathlib import Path
sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from src.analytics.demo_data import seed_demo, clear_demo

if __name__ == "__main__":
    if "--clear" in sys.argv:
        print(f"Removed {clear_demo()} demo sessions")
    else:
        seed_demo()
        print("Seeded demo sessions (ids start with DEMO-). Remove with --clear.")
