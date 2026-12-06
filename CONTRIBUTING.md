# Contributing

I would be very happy to accept your contributions to this repository in the form of merge requests. Please make sure to follow the following few guidelines for easier merging.

## Merge Requests

1. For large changes, open up an issue first to see if someone is already working on it.
2. Make sure to always open merge requests from a new branch and not from your fork's master branch.
3. You mustn't count up any version numbers in your changes.
4. If a specific version of a tool (Python version, GUI toolkit, MTP backend library) is specified in the repo, try using the same version as well, as I might not be able to merge and/or look at your changes if you are using a more recent version of a tool than myself.
5. Keep device access gated: any change that touches the Edge 1050 must go through the plan-then-confirm flow (the table, then your confirmation), and must not delete a saved location just because the loaded cache list omits it - only a row you unchecked is removed.
