# Working on REVERSE

## Authority and scope
Phase 0 is documentation only. Stop after the design review until the user explicitly starts Phase 1. A roadmap entry is a proposal, never permission to implement later work. Inspect the working tree and applicable instructions first. Preserve existing work. Keep changes within the authorized phase and report unresolved gates.

Target Windows 10 and 11 x64, CPython 3.12 and a native desktop. Use English. No Streamlit, keys, telemetry, cloud processing, remote inference or runtime downloads. Keep cases, logs, caches and reports local. Acquire approved dependencies and weights only during setup. Document tradeoffs, redistribution terms and compatibility evidence before adding packages.

## Engineering rules for future phases
- Keep domain types and numerical functions independent of Qt, storage and file formats. Pass configuration, observations and random generators explicitly. Type public interfaces and document units, frames, array shapes, domain limits and failure states.
- Use small modules, PEP 8 names, explicit exceptions and parameterized SQL. Version migrations and test recovery. Use a worker for expensive operations and keep widget updates on the GUI thread.
- Add pytest cases with each behavior change, including failure paths. Run affected tests and the available regression suite. Record commands, environment and actual outcomes. Label anything untested. Update linked specifications when contracts change.

## Scientific review
Preserve source bytes and record every transformation. Never silently fill missing values, resolve conflicts, count derivatives as independent evidence or promote an AI suggestion to a fact. Require traceable analyst decisions. Separate time order, association and causation.

Keep generator truth outside the estimator's inputs and accessible files. Declare assumptions, tolerances, noise, seeds, model versions and stopping rules. Check rank, residuals, sensitivity and uncertainty before interpreting fits. Report insufficient evidence when warranted. Distinguish synthetic performance from operational validity. Never invent results, confidence levels or compatibility claims.
