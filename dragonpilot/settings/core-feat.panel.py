# dp - params the framework itself reads. They used to be hand-written into the
# generated params_keys.h, which loses them whenever that file is taken from upstream.
ITEMS = [
  {
    # Reset DP Settings button; consumed by manager on the next start.
    "key": "dp_dev_reset_conf",
    "flags": "CLEAR_ON_MANAGER_START",
    "param_type": "BOOL",
    "default": "0",
  },
  {
    # Read by the developer panel's Show Last Errors. Its writer was the sentry hook,
    # which upstream removed in 1.0, so this stays empty until something writes it again.
    "key": "dp_dev_last_log",
    "flags": "CLEAR_ON_ONROAD_TRANSITION",
    "param_type": "STRING",
  },
]
