from dragonpilot.settings import tr

ITEMS = [
  {
    "section": "Device",
    "key": "dp_dev_go_alert",
    "type": "toggle_item",
    "title": lambda: tr("Go Alert"),
    "description": lambda: tr("Chime when the stopped car can go: the light turned green, or the car ahead pulled away.<br>Takes effect on the next drive."),
    "flags": "PERSISTENT",
    "param_type": "BOOL",
    "default": "0",
  },
]
