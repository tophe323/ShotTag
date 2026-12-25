"""On GitHub's computers, which have no NVIDIA card, the model tests run on the processor with the
same assertions (check.py --on-github sets this). Everywhere else the card is required."""
import os

NEED_GPU = os.environ.get("SHOTTAG_CHECK_ON_CPU") != "1"
