"""
StrategyForge P20.2 (V2_PROMPT 8p): the evaluators the nightly research runner
may call. An evaluator is reviewed code: written, tested and committed, then
rebuilt into the collector image, before any item naming it is queued. The
runner never writes analysis code, and an item whose evaluator is not listed
here is skipped.

Contract: REGISTRY[name](ro_conn, item) -> dict with
  n_tests       int, which must equal the item's declared `tests`
  n_pass        int
  gate_passed   bool, by the gate declared in the item (and coded here)
  summary       str, the result in a few sentences
  table_md      str, the full table, whatever it shows
  rows          list of dicts (stored as JSON with the run)

`ro_conn` is forge.db opened read-only (mode=ro). An evaluator that needs
stocks.db opens it with stocks.connect(ro=True). Evaluators compute and
return: they never write, and the runner stores their result.
"""

REGISTRY = {}
