#!/bin/bash
# dev helper: check.sh FILE.blend OUTDIR [only]  -> validator in 3 parallel parts
cd "$(dirname "$0")/.."; B=../tools/blender/blender.exe
for p in 0 1 2; do "$B" -b "$1" --python combat/validate.py -- --out "$2/val_$p.json" --part $p/3 ${3:+--only $3} --mesh-step ${4:-10} 2>&1 | grep -E 'FM_V|Error|Traceback|File "' & done; wait
