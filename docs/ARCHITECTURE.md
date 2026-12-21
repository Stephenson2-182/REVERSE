# Architecture

The application runs locally in a single desktop process. The native Qt window owns display state. A worker owns the SQLite connection. Commands are serialized, and completed case read models are delivered back to the GUI thread. Switching cases hides detached panels before Qt schedules their destruction.

| Module under src/reverse | Responsibility |
| --- | --- |
| domain | Contracts, graph traversal, chronology and deterministic findings |
| science | Motion, weighted least squares, thermal fitting and inference |
| storage | Case archive, integrity, migrations, snapshots and recovery |
| application | Operations, projections, summaries and report content |
| ui | Qt forms, interactive plots, scientific figures and printing |
| demo | Five fictional investigations and reproducible generators |

The workspace selects only eligible observations. Model fitting sees measurement arrays and declared assumptions. Simulator truth stays with the generator. A historical replay uses the original snapshot even when later reviews change eligibility. New fits use current checks.

The source-only experiment runners live outside the application package. The Windows entry point launches the UI directly and never dispatches source experiment subprocesses. See the [build guide](../packaging/BUILD.md) and [storage model](DATA_MODEL.md).

## Service boundaries

The CLI delegates to application/commands.py and application/investigations.py. storage/catalog.py owns migrations, case operations and audit events. storage/evidence.py archives bytes, validates the two synthetic scalar formats and selects provenance-aware rows. storage/recovery.py verifies consistent SQLite snapshots. An investigation uses a short single-writer transaction for selection, computation and publication. This blocks other writers during fitting and is intended for small synthetic runs. Revisit concurrency before long-running work.

Only normalized rows and requested times reach the in-process science module. The Phase 2 worker remains isolated for verification experiments. experiments/case_demo.py generates temporary synthetic inputs without persisting generator truth. An application-wide catalog with embedded original bytes replaces the proposed loose archive. This enables atomic rollback and backup at the cost of memory and database size for large media.

## Presentation boundaries

The worker loads the case read model and records assessment snapshots. The desktop form validates against the pure inference functions. Review status and file checks enter through the store projection. The application summary feeds the overview and report. Matplotlib Agg renders frozen numerical arrays independently of Qt plot visibility. The report builder emits escaped HTML and content blocks for the Qt A4 painter. No model fitting occurs during export.
