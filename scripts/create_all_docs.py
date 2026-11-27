"""Regenerate the complete TechNova sample corpus in ``sample_docs/``.

Run from the repository root either as a module or as a script::

    python -m scripts.create_all_docs
    python scripts/create_all_docs.py
"""

import sys
from pathlib import Path

# Allow direct execution (`python scripts/create_all_docs.py`) as well as
# module execution (`python -m scripts.create_all_docs`).
sys.path.insert(0, str(Path(__file__).resolve().parent))

import create_hr_policy  # noqa: E402
import create_onboarding_guide  # noqa: E402
import create_remote_work_policy  # noqa: E402
import create_security_policy  # noqa: E402
import create_travel_expense_policy  # noqa: E402,F401

print("All sample documents generated in sample_docs/")
