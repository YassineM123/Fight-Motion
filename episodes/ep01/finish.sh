#!/bin/bash
# Waits for a running render, then does everything that is left. Safe to start again after an interruption.
cd "$(dirname "$0")"; P=../../.venv/Scripts/python.exe; T=../../.venv-tts/Scripts/python.exe; mkdir -p build/logs
while tasklist | grep -qi blender.exe; do sleep 20; done; sleep 10
for try in 1 2 3; do $P render.py >> build/render_out.txt 2>&1; $P render.py | grep -q "everything is rendered" && break; done
$P render.py 2>&1 | grep -q "everything is rendered" || { echo "RENDER INCOMPLETE"; exit 1; }
$P thumb.py render || exit 1
for k in 0 1 2; do $P edit.py part $k 3 > build/logs/part$k.txt 2>&1 & done; wait; cat build/logs/part?.txt
$P edit.py join 3 || exit 1
for k in 1 2 3; do $P promo.py make $k > build/logs/promo$k.txt 2>&1 & done; wait; cat build/logs/promo?.txt
echo DONE
