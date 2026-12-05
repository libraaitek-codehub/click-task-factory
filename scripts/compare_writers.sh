#!/usr/bin/env bash
# Compare writer + solver model pairs on the SAME cells, with M70 (agent zone) and M72 (hidden paths).
#
#   source ~/.factory_keys            # keys stay in your own terminal
#   bash scripts/compare_writers.sh [candidates] [seed] [case ...]
#
# Fair-test rules:
#   - same seed and no --adaptive, so every case gets the same cells in the same order;
#   - lessons are frozen: lessons.json is restored before each case, so a later case does not
#     learn from an earlier one;
#   - no backup writers (FACTORY_FALLBACKS=""), so a case never quietly uses another model;
#   - the difficulty judge is terminus-2 + the case's own writer model (scripts/judge_staged.py);
#   - every case writes to its own staging folder build/compare/<case>/, never to tasks/;
#   - the dollar cap (FACTORY_MAX_USD, default 3) is shared by all runs and is never crossed.
# Free cases run first, the paid writer last, so the cap can only cut the last case short.
# HIDDEN=0 runs without --hidden-paths (M72); its results go to <case>-nohidden, so they never
# overwrite a hidden-paths run of the same case.
# ZONE=0 skips the agent judge (no paid call at all in a free case); judge the staged tasks later
# with scripts/judge_staged.py, so every case is scored by the same judge.
set -u
cd "$(dirname "$0")/.."
N="${1:-5}"; SEED="${2:-11}"; shift 2 2>/dev/null || shift $#
CASES=("$@"); [ ${#CASES[@]} -eq 0 ] && CASES=(nemotron+nemotron ernie+nemotron ernie+ernie haiku+nemotron)
# Nemotron is served by NVIDIA's free API (NVIDIA_API_KEY; no daily cap) unless NEMO_HOST=openrouter
if [ "${NEMO_HOST:-nvidia}" = openrouter ]; then NB=openrouter; NEMO="nvidia/nemotron-3-ultra-550b-a55b:free"
else NB=nvidia; NEMO="nvidia/nemotron-3-ultra-550b-a55b"; fi
ERNIE="baidu/ernie-5.5-flash-preview:free"
: "${FACTORY_MAX_USD:=3}"
mkdir -p build/compare runs
FROZEN=build/compare/lessons-frozen.json
[ -f "$FROZEN" ] || cp runs/lessons.json "$FROZEN"

HP="--hidden-paths"; TAG=""
[ "${HIDDEN:-1}" = 0 ] && { HP=""; TAG="-nohidden"; }
for case in "${CASES[@]}"; do
  writer="${case%%+*}"; solver="${case##*+}"; label="$case$TAG"
  case "$writer" in
    haiku)    WB=anthropic;  WM=claude-haiku-5-5 ;;
    nemotron) WB=$NB; WM="$NEMO" ;;
    ernie)    WB=openrouter; WM="$ERNIE" ;;
    *) echo "unknown writer $writer"; exit 2 ;;
  esac
  case "$solver" in
    nemotron) SB=$NB; SM="$NEMO" ;;
    ernie)    SB=openrouter; SM="$ERNIE" ;;
    haiku)    SB=anthropic;  SM=claude-haiku-5-5 ;;   # same family as a Haiku writer: a less independent check
    *) echo "unknown solver $solver"; exit 2 ;;
  esac
  cp "$FROZEN" runs/lessons.json
  echo "=== case $label: writer $WB:$WM, solver $SB:$SM, $N candidates, seed $SEED ==="
  FACTORY_BACKEND="$WB" FACTORY_MODEL="$WM" \
  FACTORY_SOLVER_BACKEND="$SB" FACTORY_SOLVER_MODEL="$SM" \
  FACTORY_FALLBACKS= FACTORY_MAX_USD="$FACTORY_MAX_USD" FACTORY_MAX_CALLS="${FACTORY_MAX_CALLS:-220}" \
    .venv/bin/python -u -m factory run --tasks "$N" --candidates "$N" --seed "$SEED" \
      $([ "${ZONE:-1}" = 1 ] && echo --agent-zone --attempts 2) $HP --stage "build/compare/$label" \
      > "runs/compare_$label.log" 2>&1
  echo "  exit $? ; log runs/compare_$label.log"
  grep -E "=== candidate|REJECTED|agent-zone|accepted ->|stopping" "runs/compare_$label.log" | sed 's/^/  /'
  cat .cache/spend.json; echo
done
cp "$FROZEN" runs/lessons.json
