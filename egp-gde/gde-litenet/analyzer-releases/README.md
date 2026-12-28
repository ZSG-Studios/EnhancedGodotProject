# Analyzer release tracking for the pinned LiteEntitySystem

The LiteEntitySystem submodule is an exact upstream pin, and its `LiteEntitySystemAnalyzer` project ships no
release-tracking files, so building it reports RS2008. `Directory.Build.props` passes the files in
`LiteEntitySystemAnalyzer/` to that project as `AdditionalFiles`, which is how the release-tracking analyzer
finds them, without changing the submodule. When the pin moves, list any rule the new release adds or
changes in `AnalyzerReleases.Shipped.md` under that release.
