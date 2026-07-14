#!/usr/bin/env python3
"""Convenience entrypoint so the pipeline can be run without installing
the package: `python run_pipeline.py --years 2023 2024`.
"""

import sys
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parent / "src"))

from vendor_analytics.pipeline import main

if __name__ == "__main__":
    main()
