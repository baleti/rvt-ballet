# Failure list (Revit open gate), aggregate only, minimal repros
1. Revit 2024 killed ~50% of opens in the CI guest (8/16 on 2026-10-29, content independent). Repro: python3 tools/mini_open.py 2024 <same file> x4. Mitigation: api_stage retries 5x. Host disk was 98-100% full at the time (possible cause, unproven). Re-measure queued: pipeline 220210_mini_rate.
