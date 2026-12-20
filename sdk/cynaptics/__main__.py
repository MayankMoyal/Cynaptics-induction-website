"""Run the CLI as `python -m cynaptics` when the cynaptics script is not on PATH."""
import sys

from .cli import main

sys.exit(main())
