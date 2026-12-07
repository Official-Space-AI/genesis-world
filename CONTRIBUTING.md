# Contributing to the SpaceAI fork of Genesis

This repository is the fork that SpaceAI publishes of
[Genesis World](https://github.com/Genesis-Embodied-AI/genesis-world). Its own work lives on the branch
`spaceai/v1.0`; the branch `main` follows upstream Genesis.

## Where to go

| You want to | Go to |
|---|---|
| Report a bug or ask a question about the fork (the hyperelastic FEM materials, the stress getters, `DeformableContact`, `GraspDataFile`) | [OpenPhysGraspGen issues](https://github.com/Official-Space-AI/OpenPhysGraspGen/issues), with "genesis fork" in the title |
| Report a security problem | [SECURITY.md](SECURITY.md), never a public issue |
| Report something that also happens in upstream Genesis | [Genesis issues](https://github.com/Genesis-Embodied-AI/genesis-world/issues) |

The issue tracker of this repository is off, so that the fork has a single place for reports.

## Pull requests

Open pull requests against `spaceai/v1.0`. They follow the
[contribution guide of OpenPhysGraspGen](https://github.com/Official-Space-AI/OpenPhysGraspGen/blob/main/CONTRIBUTING.md)
(sign-off, review by a maintainer) and the conventions of this repository:

- [AGENTS.md](AGENTS.md) for the rules of the code of the fork (ASCII source, per-worktree caches, how to run the tests);
- [.github/contributing/](.github/contributing/) for the upstream coding, testing and pull request conventions.

A change that also fixes upstream Genesis is best sent to upstream first, so that the fork stays close to it.

## Conduct

Participation follows the [Code of Conduct](CODE_OF_CONDUCT.md).
