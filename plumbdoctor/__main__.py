"""Allow running the package as a script: python -m plumbdoctor."""

import sys

from .cli import main

sys.exit(main())
