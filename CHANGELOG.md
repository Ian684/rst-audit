# Changelog

All notable changes to `rst-audit` will be documented in this file.

## [0.1.1] - 2026-12-22

### Fixed
- Count structural, combinational, and blackbox modules without sequential `always` blocks in `metrics.modules_scanned` (previously reported as `Modules: 0` on files like `fault-v/final/design/verify/threshold_probe.v` and `macros/blackbox.v`).

### Added
- `metrics.seq_modules` alongside `metrics.modules_scanned` so sequential-only counts remain available.
- Unit test `test_structural_module_counted`.
