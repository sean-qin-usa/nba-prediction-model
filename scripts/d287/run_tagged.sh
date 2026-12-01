#!/bin/bash
# D282: re-price every season 2007-08..2025-26 on today's model state with the hybrid availability feed
# (data/p_out_hybrid.csv.gz), against the DB snapshot, in four parallel chunks. Output data/d281/hybrid_<n>*.csv
cd "$(dirname "$0")/../.." || exit 1
O=data/d281; n=0
for chunk in 2007-08,2008-09,2009-10,2010-11,2011-12 2012-13,2013-14,2014-15,2015-16,2016-17 2017-18,2018-19,2019-20,2020-21,2021-22 2022-23,2023-24,2024-25,2025-26; do
  n=$((n+1))
  ( SOFT_AVAIL=1 POUT_ARTIFACT=${POUT:-p_out_hybrid.csv.gz} PROD_SEASONS=$chunk CAPSTONE_OUT=$O/${TAG:-hybrid}_$n.csv PROD_JSON_OUT=$O/${TAG:-hybrid}_$n.json COMPONENT_OUT=$O/${TAG:-hybrid}_${n}_comp.csv \
    python3 -c "
import pathlib, runpy, nbapred.config as c, nbapred.db as d
p = pathlib.Path('data/session_inputs/replay/snap5.duckdb').resolve(); c.DB_PATH = p; d.DB_PATH = p
runpy.run_path('scripts/prod_by_season.py', run_name='__main__')" > $O/${TAG:-hybrid}_$n.log 2>&1; echo "chunk $n ($chunk): exit $? | $(grep -c . $O/${TAG:-hybrid}_${n}_comp.csv 2>/dev/null) rows | $(grep -c Traceback $O/${TAG:-hybrid}_$n.log) tracebacks" ) &
done
wait
