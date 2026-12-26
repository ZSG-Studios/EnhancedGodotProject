# JoltLN exact-tick rollback regression

Select `--cases rollback` in the [QualityAddons runner](../runner/README.md).
The fixture runs 35 checks on one inactive Jolt Physics 2D space with a real
rigid body. It checks native snapshot controls, sparse ticks and holes, repeated
capture, ordered replay, replacing a branch, and pruning after ring eviction.
The runner compiles the production JoltLN wrapper sources from the matched addon
prefix. All snapshots are restored in the space that captured them.
