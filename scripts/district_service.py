"""The skin's one Python instance. Kodi starts an interpreter for every RunScript, which is slow, so all loops run here
for the whole session: district_host.py in the main thread, the others as threads (TASKS).

A window asks for its task with the include DS_PyRun: it sets district.run.<task> (1, or a value like "sub:3") and
wakes this instance with NotifyAll(district.run,<task>); it starts this script only while no instance runs. A newer
run of a task replaces the older one, and an error in one task does not touch the others.
"""
import importlib
import sys
import threading

import xbmc
import xbmcvfs

# Kodi does not always add this folder to sys.path
SCRIPTS_DIR = xbmcvfs.translatePath('special://skin/scripts/')
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
from district_common import logger, window_labels  # noqa: E402

log = logger('district_service')

RUN = 'district.run.'
SENDER = 'district.run'
# task: (module, function, whether it gets the request's value)
TASKS = (
    ('home', 'district_home', 'home_main', False),
    ('player', 'district_home', 'player_main', False),
    ('info', 'district_studio', 'main', False),
    ('videos', 'district_studio', 'videos', False),
    ('streams', 'district_streams', 'watch', False),
    ('streampick', 'district_streams', 'pick', True),
    ('search', 'district_search', 'main', False),
)
# the requests, read by the host loop with its tick
RUN_LABELS = window_labels(*(RUN + task[0] for task in TASKS))


class Tasks:
    """Starts the tasks the windows ask for, each in a thread."""

    def __init__(self, home):
        self.home = home
        self.lock = threading.Lock()  # poll() runs in the loop and in Kodi's notification callback

    def poll(self, flags=None):
        """flags: the values of RUN_LABELS from the loop's tick; None: read the properties here."""
        if flags is not None and not any(flags):
            return
        with self.lock:
            for i, (name, module, func, with_value) in enumerate(TASKS):
                if flags is not None and not flags[i]:
                    continue
                value = self.home.getProperty(RUN + name)
                if value:
                    self.home.clearProperty(RUN + name)
                    self.start(name, module, func, (value,) if with_value else ())

    def start(self, name, module, func, args=()):
        def run():
            try:
                getattr(importlib.import_module(module), func)(*args)
            except Exception:  # one task's error must not end the others
                import traceback  # here, as loading it takes long
                log('task %s failed:\n%s' % (name, traceback.format_exc()), xbmc.LOGERROR)
        log('task %s' % name)
        threading.Thread(target=run, name='district_' + name).start()


def main():
    import xbmcgui
    import district_host
    home = xbmcgui.Window(district_host.HOME)
    district_host.main(Tasks(home))


if __name__ == '__main__':
    main()
