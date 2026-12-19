# KURO Phase 7C — Coding Workspace and Local Project Inventory

## Goal

Give the Coding Engine safe project context before connecting any reasoning model or code execution provider.

## User workflow

1. Select the **Coding** area.
2. Tap **Import project files**.
3. Select source or text files through Android's system document picker.
4. Review the imported file list.
5. Tap **Review imported project** or type a coding request and run it.
6. KURO returns a local project inventory. Clear the temporary workspace when finished.

## Supported file types

Python, Kotlin, Java, JavaScript, TypeScript, JSX/TSX, HTML, CSS/SCSS, JSON, XML, Markdown, YAML, TOML, SQL, shell scripts and selected text/configuration files.

## Limits

- 25 files maximum.
- 120,000 characters per file.
- 1,000,000 characters across the temporary workspace.
- 80,000 characters in a bounded reasoning context bundle.
- Context bundles include complete files only; files that do not fit are reported as omitted.

## Local structural inventory

- File and language counts.
- Line and character counts.
- Likely project entry files.
- TODO, FIXME and common debug/log markers.
- Possible hard-coded API-key, token, client-secret or password assignments. Values are never shown in the report.

These are lightweight heuristics, not syntax parsing, dependency resolution, vulnerability scanning or AI code review.

## Privacy and safety

- Android's Storage Access Framework presents the file picker; KURO does not request broad storage permissions.
- Files are read on-device and retained only in temporary app memory.
- No network permission, upload, external model call, file write, patch application or code execution is used by this milestone.
- Clearing the workspace removes active references. Android controls when memory is reclaimed; this is not a guaranteed secure memory wipe.
- Imported source may contain credentials. The local scanner flags some common patterns but cannot guarantee detection.

## Not implemented yet

- Whole-repository GitHub import.
- AI reasoning over all imported files.
- Syntax-aware diagnostics and language-server integration.
- Patch/diff generation and a user approval screen for applying changes.
- Isolated build/test execution.
- Git branch/commit/write operations.

## Verification

The Android unit suite covers file type, binary and size rejection, multiple languages, entry-file detection, TODO markers, secret-value redaction, bounded context assembly, workspace clearing and Coding Engine integration.
