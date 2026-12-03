# Documentation of the SpaceAI fork

Sources of the documentation of the components the fork adds to Genesis, in English (`en/`) and Korean (`ko/`), built
with Sphinx and MyST Markdown. The upstream documentation stays in the `doc` submodule.

Build it from the root of the checkout, with Genesis installed in the environment:

```bash
pip install -r spaceai_docs/requirements.txt
sphinx-build -W -b html spaceai_docs spaceai_docs/_build/html
```

`readthedocs.yaml` builds the same site on Read the Docs, for a project whose configuration file path is set to
`spaceai_docs/readthedocs.yaml`.
