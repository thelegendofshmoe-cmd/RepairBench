"""settings.py - RepairBench's small settings file, data/settings.json."""
import json
import os
import threading

DEFAULTS = {
    "port": 8765,
    "share_on_network": False,      # let other computers at home (like Buddy's) search too
    "language": "en",
    "file": "",                     # the offline file in use, inside data/
    "last_update_check": 0,
    "newest_seen": "",              # version like 2026-12 from the last check
    "newest_url": "",
    "newest_file": "",
    "backup_dir": "",               # where the nightly backup goes; "" is data/backups (see backup.py)
    "backup_last": 0,               # when the last one worked, and what went wrong since if anything did
    "backup_error": "",
    "buddy_url": "",                # Buddy's photo look on this computer, e.g. http://127.0.0.1:8765 (he sets it himself)
    "buddy_key": "",                # the key Buddy gave with it (see photo.py)
}
_lock = threading.Lock()


class Settings:
    def __init__(self, data_dir):
        self.path = os.path.join(data_dir, "settings.json")
        self.data = dict(DEFAULTS)
        try:
            with open(self.path, encoding="utf-8") as f:
                saved = json.load(f)
            if isinstance(saved, dict):
                self.data.update({k: v for k, v in saved.items() if k in DEFAULTS})
        except (OSError, ValueError):
            pass

    def __getitem__(self, key):
        return self.data[key]

    def update(self, **kw):
        with _lock:
            self.data.update({k: v for k, v in kw.items() if k in DEFAULTS})
            os.makedirs(os.path.dirname(self.path), exist_ok=True)
            tmp = self.path + ".tmp"
            with open(tmp, "w", encoding="utf-8") as f:
                json.dump(self.data, f, indent=2)
            os.replace(tmp, self.path)
