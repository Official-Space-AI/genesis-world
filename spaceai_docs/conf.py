# SPDX-FileCopyrightText: Copyright (c) 2026 SpaceAI
# SPDX-License-Identifier: Apache-2.0
# Added by SpaceAI (2026) to the fork of Genesis: the configuration of the documentation of the fork.
import os
import sys

# The documentation describes the checkout it lives in, ahead of any installed Genesis
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), os.pardir)))

import genesis as gs

gs.init(backend=gs.cpu, logging_level="warning")

project = "Genesis fork PhysGraspGen"
copyright = "2026 SpaceAI"
author = "SpaceAI"
release = gs.__version__
version = gs.__version__

extensions = [
    "sphinx.ext.autodoc",
    "sphinx.ext.napoleon",
    "sphinx.ext.mathjax",
    "myst_parser",
]
myst_enable_extensions = ["colon_fence", "dollarmath"]
myst_heading_anchors = 3
autodoc_member_order = "bysource"
autodoc_typehints = "none"
napoleon_numpy_docstring = True
napoleon_google_docstring = False

exclude_patterns = ["_build", "README.md"]
html_theme = "alabaster"
html_title = f"Genesis fork PhysGraspGen {gs.__version__}"
