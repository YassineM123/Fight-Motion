#!/bin/bash
# Fight Motion Combat, one step or everything:  bash combat/build.sh [rig|bake|check|export|video|all]
cd "$(dirname "$0")/.."; B=../tools/blender/blender.exe; P=.venv/Scripts/python.exe
BLEND=assets/combat/FightMotion_Combat.blend; OUT=exports/combat; mkdir -p $OUT
F='FM_|Error|Traceback|File "'; run() { "$B" -b "$@" </dev/null 2>&1 | grep -E "$F" | grep -vE 'MakeHuman|^Saved'; }
step=${1:-all}; is() { [ $step = all ] || [ $step = $1 ]; }
is rig && run assets/fm_base.blend --python combat/build_rig.py -- --out assets/combat/rig_stage.blend
is bake && run assets/combat/rig_stage.blend --python combat/bake.py -- --out $BLEND
if is check; then       # three CPU processes, then one report
  for p in 0 1 2; do run $BLEND --python combat/validate.py -- --out $OUT/_val_$p.json --part $p/3 --mesh-step ${2:-3} & done; wait
  "$P" -c "
import json,glob,os
fs=sorted(glob.glob('$OUT/_val_*.json')); r=sorted((x for f in fs for x in json.load(open(f))),key=lambda x:x['action'])
json.dump({'actions':len(r),'failed':[x['action'] for x in r if x['fail']],'results':r},open('$OUT/validation.json','w'),indent=1); [os.remove(f) for f in fs]
print('FM_REPORT %d actions, %d failed'%(len(r),sum(bool(x['fail']) for x in r)))"
fi
if is export; then
  for f in glb fbx; do (run $BLEND --python combat/export.py -- --fmt $f --out $OUT/FightMotion_Combat.$f
                        run $BLEND --python combat/verify_export.py -- --file $OUT/FightMotion_Combat.$f --report $OUT/verify_$f.json) & done; wait
fi
is video && run $BLEND --python combat/preview.py -- --video $OUT/previews --force --ffmpeg "$(ls -d "$PWD"/.venv/Lib/site-packages/imageio_ffmpeg/binaries/ffmpeg-win* | head -1 | sed 's#^/\(.\)/#\1:/#')"
true
