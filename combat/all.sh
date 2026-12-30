#!/bin/bash
# dev helper: all.sh rig|bake [only]
cd "$(dirname "$0")/.."; B=../tools/blender/blender.exe; F='FM_|Error|Traceback|File "|line [0-9]'
[ "$1" = rig ] && "$B" -b assets/fm_base.blend --python combat/build_rig.py -- --out assets/combat/rig_stage.blend 2>&1 | grep -E "$F" | grep -v MakeHuman
"$B" -b assets/combat/rig_stage.blend --python combat/bake.py -- --out assets/combat/test.blend --manifest test.json ${2:+--only $2} 2>&1 | grep -E "$F" | grep -v MakeHuman
