<!-- banner:start -->
<p align="center"><img src="docs/images/banner.png" alt="rst-audit" width="100%"></p>
<!-- banner:end -->

# rst-audit

`rst-audit` is a zero-dependency Verilog/SystemVerilog static auditor for reset bugs and Reset Domain Crossings (`RST_RDC`, `RST_MIXED_POLARITY`, `RST_MIXED_STYLE`, `RST_UNRESET_REG`, `RST_ASYNC_DEASSERT`, `RST_HIGH_FANOUT`, `RST_IN_SENSITIVITY_NO_CHECK`).

### Quick start

```sh
git clone https://github.com/Ian684/rst-audit.git
cd rst-audit

python -m rst_audit audit examples/clean_sync.v --strict
python -m rst_audit audit examples/buggy_rdc_top.v --format md
python -m rst_audit compare base_findings.json cand_findings.json --strict
```

## Development

Requires Python 3.10+; zero external dependencies.

```sh
python -m unittest discover -s tests -v
python -m compileall -q rst_audit tests
```

## License

Copyright © 2026 Ian684. Licensed under the MIT License; see [LICENSE](LICENSE).
