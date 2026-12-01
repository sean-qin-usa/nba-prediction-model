#!/bin/bash
# D281: one availability variant of the production model over 2012-13..2025-26, against the DB snapshot.
# usage: run_variant.sh <name> [ENV=VALUE ...]
cd "$(dirname "$0")/../.." || exit 1
name=$1; shift; O=data/d281
env "$@" PROD_SEASONS=2012-13,2013-14,2014-15,2015-16,2016-17,2017-18,2018-19,2019-20,2020-21,2021-22,2022-23,2023-24,2024-25,2025-26 \
  CAPSTONE_OUT=$O/$name.csv PROD_JSON_OUT=$O/$name.json COMPONENT_OUT=$O/${name}_comp.csv \
  python3 -c "
import pathlib, runpy, nbapred.config as c, nbapred.db as d
p = pathlib.Path('data/session_inputs/replay/snap5.duckdb').resolve(); c.DB_PATH = p; d.DB_PATH = p
runpy.run_path('scripts/prod_by_season.py', run_name='__main__')" > $O/$name.log 2>&1
echo "$name: exit $? | $(grep -c . $O/${name}_comp.csv 2>/dev/null) rows | $(grep -m1 'AVAILABILITY TIER' $O/$name.log)"
