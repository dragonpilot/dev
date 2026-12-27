# dp - LITE hardware detection (o3-v2)

set_lite_hw() {
  if grep -q "tici" /sys/firmware/devicetree/base/model 2>/dev/null; then
    # dp - exit 0 means "probed, no amplifier"; a probe that cannot run is not Lite (see lite_hw.py).
    # stderr is left alone so the launch log says why a probe failed.
    if python -m dragonpilot.system.hardware.lite_hw; then
      echo "Lite HW"
      export LITE=1
    fi
  fi
}
DP_LAUNCH_HOOKS="$DP_LAUNCH_HOOKS set_lite_hw"
