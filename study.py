"""Reproduce the fixed sample offline. Use --figures to regenerate the charts."""
import argparse
import json
from betf.study import run

if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("--figures", action="store_true")
    args = parser.parse_args()
    print(json.dumps(run(), indent=2))
    if args.figures:
        from betf.figures import draw
        draw()
