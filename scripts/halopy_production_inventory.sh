#!/bin/sh
set -eu

cd /home/ubuntu/halopy
printf 'HALOPY_DEPLOYED_SHA='
git rev-parse HEAD
exec /home/ubuntu/halopy/venv/bin/python -m pip freeze --all