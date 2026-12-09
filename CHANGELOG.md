# Changelog

Changes to the Kosika language, runtime and Studio. Newest first. The longer,
task-by-task log of what was tested is `CHANGELOG-claude.md`.

## 1.0.0

The version number moves from 0.1.0 to 1.0.0. Nothing in the language, the
runtime or the tools changed in this release; only the number and the places
that show it.

- Package version (`pyproject.toml`, `kosika.__version__`) is 1.0.0.
- The language contract identifier is `kosika-language/1.0.0` (it is built from
  the package version).
- The MCP server version, the language server version, the VS Code extension
  and the Studio desktop build identity all say 1.0.0.
- `README.md`, `KOSIKA.md`, `GETTING_STARTED.md` and `EXAMPLES_GUIDE.md` use the
  new number.

Left alone on purpose: the version numbers of example manifests, the phone MCP
tool (`phoneMCPVersion`), the older design notes that describe the language as
it was at 0.1.0, and the package name in `pyproject.toml`.

## 0.1.0

The first public prototype.
