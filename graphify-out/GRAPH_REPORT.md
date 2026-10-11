# Graph Report - boslexicon  (2026-10-11)

## Corpus Check
- cluster-only mode — file stats not available

## Summary
- 264 nodes · 392 edges · 16 communities (5 shown, 11 thin omitted)
- Extraction: 95% EXTRACTED · 5% INFERRED · 0% AMBIGUOUS · INFERRED: 20 edges (avg confidence: 0.86)
- Token cost: 0 input · 0 output

## Community Hubs (Navigation)
- Community 0
- Community 1
- Community 2
- Community 3
- Community 4
- Community 5
- Community 6
- Community 7
- Community 8
- Community 9
- Community 10
- Community 14

## God Nodes (most connected - your core abstractions)
1. `cli()` - 27 edges
2. `Settings` - 25 edges
3. `TestConfiguration` - 18 edges
4. `_check_file()` - 13 edges
5. `_check_function_doc()` - 11 edges
6. `print_error()` - 9 edges
7. `show_settings()` - 8 edges
8. `TestCLIGlobalOptions` - 8 edges
9. `Violation` - 7 edges
10. `main()` - 7 edges

## Surprising Connections (you probably didn't know these)
- `TestConfiguration` --uses--> `Settings`  [INFERRED]
  tests/test_configuration.py → boslexicon/settings.py
- `cli()` --uses--> `Settings`  [INFERRED]
  boslexicon/cli/cli.py → boslexicon/settings.py
- `Settings` --uses--> `ConfigurationError`  [INFERRED]
  boslexicon/settings.py → boslexicon/exc.py
- `cli()` --calls--> `print_error()`  [EXTRACTED]
  boslexicon/cli/cli.py → boslexicon/cli/utils.py
- `main()` --calls--> `cli()`  [EXTRACTED]
  boslexicon/main.py → boslexicon/cli/cli.py

## Import Cycles
- None detected.

## Communities (16 total, 11 thin omitted)

### Community 0 - "Community 0"
Cohesion: 0.08
Nodes (18): _check_file(), _check_function_doc(), _constructor_has_args(), _first_doc_line(), _function_has_args(), _function_has_keyword_args(), _function_uses_return_or_yield(), _has_doc_comment() (+10 more)

### Community 1 - "Community 1"
Cohesion: 0.06
Nodes (5): cli(), TestCLIErrorHandling, TestCLIGlobalOptions, TestCLISettings, TestCLIVersion

### Community 3 - "Community 3"
Cohesion: 0.07
Nodes (7): print_error(), print_info(), print_success(), TestConsole, TestPrintError, TestPrintInfo, TestPrintSuccess

### Community 5 - "Community 5"
Cohesion: 0.13
Nodes (5): cli_context(), mock_console(), mock_settings(), runner(), temp_dir()

### Community 8 - "Community 8"
Cohesion: 0.24
Nodes (3): BoslexiconError, ConfigurationError, FileError

## Knowledge Gaps
- **2 isolated node(s):** `release.sh script`, `boslexicon`
  These have ≤1 connection - possible missing edges. (Counts symbols only; 128 node(s) total have ≤1 connection when file, concept and rationale nodes are included.)
- **11 thin communities (<3 nodes) omitted from report** — run `graphify query` to explore isolated nodes.

## Suggested Questions
_Questions this graph is uniquely positioned to answer:_

- **Why does `cli()` connect `Community 1` to `Community 2`, `Community 3`, `Community 4`, `Community 6`?**
  _High betweenness centrality (0.295) - this node is a cross-community bridge._
- **Are the 17 inferred relationships involving `cli()` (e.g. with `Settings` and `.test_cli_without_arguments()`) actually correct?**
  _`cli()` has 17 INFERRED edges - model-reasoned connections that need verification._
- **What connects `release.sh script`, `boslexicon` to the rest of the system?**
  _2 weakly-connected nodes found - possible documentation gaps or missing edges._
- **Should `Community 0` be split into smaller, more focused modules?**
  _Cohesion score 0.07712765957446809 - nodes in this community are weakly interconnected._
- **Why does `Settings` connect `Community 2` to `Community 8`, `Community 1`, `Community 4`, `Community 5`?**
  _High betweenness centrality (0.281) - this node is a cross-community bridge._
- **Are the 3 inferred relationships involving `Settings` (e.g. with `cli()` and `ConfigurationError`) actually correct?**
  _`Settings` has 3 INFERRED edges - model-reasoned connections that need verification._
- **Should `Community 1` be split into smaller, more focused modules?**
  _Cohesion score 0.05893719806763285 - nodes in this community are weakly interconnected._