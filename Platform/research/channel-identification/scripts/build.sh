#!/usr/bin/env bash
set -eu
cd "$(dirname "$0")/.."
cmake -S integration -B .local/build -G Ninja -DBUILD_TESTING=OFF \
  -DPLATFORM_ENABLE_NS3=ON -DCMAKE_PREFIX_PATH="${PLATFORM_NS3_PREFIX:-$HOME/.local/ns3/3.47}"
cmake --build .local/build --parallel 2
