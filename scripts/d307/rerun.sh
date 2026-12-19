#!/bin/bash
# D307: the published spread and totals backtests rebuilt after the historical injury table was re-parsed.
# Run from the repo root AFTER: scripts/d307/rebuild_pit.py <snapshot>, d201_pout_artifact.py (POUT_REAL=p_out_d307.csv.gz, on
# the snapshot), LAG_NIGHT=1 POUT_REAL=p_out_d307.csv.gz d280/synthetic_feed.py, and the D295 pricing run
# (TAG=lag LAG_NIGHT=1 POUT=p_out_hybrid_lag.csv.gz TANK_SEASON_FLOOR=2007-08 MKT_ALIAS=1 d287/run_tagged.sh).
# The live piece weights are NOT rewritten (no WRITE_LIVE_WEIGHTS). Logs in data/d307/logs/.
cd "$(dirname "$0")/../.." || exit 1
export PATH=/usr/bin:$PATH
L=data/d307/logs; SNAP=data/session_inputs/replay/snap5.duckdb
step() { local n=$1; shift; "$@" > "$L/$n.txt" 2>&1; echo "$n: exit $?, $(wc -l < "$L/$n.txt") lines"; }
TAG=lag step 1_wf_margin python3 scripts/d291/wf_margin.py
step 2_frames_honest python3 scripts/d282/rebuild_frames.py honest data/d291/wf_margin.csv --drop
step 3_offset_frame python3 scripts/d204_offset_frame.py
step 4_frames_spread python3 scripts/d282/rebuild_frames.py spread --drop
step 5_gate python3 scripts/d277/gate.py
TOTALS_LAG_NIGHT=1 step 6_totals_gate python3 scripts/d266/totals_gate.py $SNAP
TOTALS_LAG_NIGHT=1 bash scripts/d277/run_all.sh > "$L/7_run_all.txt" 2>&1; echo "7_run_all: exit $?"; cat "$L/7_run_all.txt"
step 8_totals_lagged python3 scripts/d295/totals_lagged_gate.py $SNAP
step 9_headline python3 scripts/d304/headline.py
