# Security policy

## Supported versions

| Version | Supported |
|---|---|
| `v1.0.0-spaceai`, the latest release of the fork | Yes |
| The branch `main`, which follows upstream Genesis | Report to upstream Genesis |

## Reporting a vulnerability

Please do not open a public issue, discussion or pull request for a security problem.

Report it privately by email to **oss.spaceai@gmail.com**, or through
[private vulnerability reporting of OpenPhysGraspGen](https://github.com/Official-Space-AI/OpenPhysGraspGen/security/advisories/new)
with "genesis fork" in the title. Include the affected version or commit, a description of the problem and its
impact, and steps or a minimal script to reproduce it.

The process and the response times are those of the
[security policy of OpenPhysGraspGen](https://github.com/Official-Space-AI/OpenPhysGraspGen/blob/main/SECURITY.md).
A problem that also affects upstream Genesis is passed on to its maintainers once the reporter agrees.

## Supply chain

The CI of the fork ("SpaceAI checks") builds an SPDX and a CycloneDX bill of materials on every push to
`spaceai/**`.
