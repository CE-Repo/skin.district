"""Eclipse's one Python instance.

Kodi starts every RunScript in a Python interpreter of its own: built, the modules imported, then torn
down again. Home, the info dialog, the video library and the video OSD each had a loop of their own,
started like that every time the window opened. Now one instance runs for the whole Kodi session and
runs those loops as threads of its own:

    the host loop (eclipse_host.py)          in the main thread, the whole session
    eclipse_home.home_main                   while Home is open                  task "home"
    eclipse_home.player_main                 OSD ratings during playback         task "player"
    eclipse_studio.main                      while the video info dialog is open task "info"
    eclipse_studio.videos                    while the video library is open     task "videos"
    eclipse_streams.watch                    OSD subtitle / audio lists          task "streams"
    eclipse_streams.pick                     a stream chosen in those lists      task "streampick"
    eclipse_search.main                      while the search window is open     task "search"

A window asks for its task with the include EC_PyRun (Includes_Eclipse.xml; EC_PyRunClick on a click):

    SetProperty(eclipse.run.<task>,1,home)   the request, kept until this instance takes it (a task that
                                              takes a value gets the property's, e.g. "sub:3")
    NotifyAll(eclipse.run,<task>)            wakes it at once (Tasks.poll from onNotification)
    RunScript(.../eclipse_service.py)        only while no instance runs ($EXP[EC_PyHostDown])

The host loop also looks at the requests with every tick (in its one info label call), so a request
made while this instance was still starting is taken too. Each task behaves as its script did before:
it sets its token (a newer run takes over, the older one ends), ends on its own once its window has
gone, and an error in one task is logged and touches neither the others nor the host loop.

The scripts can still be run on their own (RunScript(eclipse_home.py) and so on), as before.
"""
import importlib
import sys
import threading
import traceback

import xbmc
import xbmcvfs

# the skin's scripts folder, for the modules below (Kodi does not always add it to sys.path)
SCRIPTS_DIR = xbmcvfs.translatePath('special://skin/scripts/')
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
from eclipse_common import logger, window_labels  # noqa: E402

log = logger('eclipse_service')

RUN = 'eclipse.run.'
SENDER = 'eclipse.run'
# task: (module, function, whether the function is handed the request's value)
TASKS = (
    ('home', 'eclipse_home', 'home_main', False),
    ('player', 'eclipse_home', 'player_main', False),
    ('info', 'eclipse_studio', 'main', False),
    ('videos', 'eclipse_studio', 'videos', False),
    ('streams', 'eclipse_streams', 'watch', False),
    ('streampick', 'eclipse_streams', 'pick', True),
    ('search', 'eclipse_search', 'main', False),
)
# the requests, read by the host loop with its tick (Tasks.poll)
RUN_LABELS = window_labels(*(RUN + task[0] for task in TASKS))


class Tasks(object):
    """Starts the tasks the windows ask for, each in a thread of its own."""

    def __init__(self, home):
        self.home = home
        self.lock = threading.Lock()  # poll() runs in the loop and in Kodi's notification callback

    def poll(self, flags=None):
        """Start what has been asked for. flags: the values of RUN_LABELS the loop read with its tick
        (only a hint: only the requests set there are looked at); None: look at all the properties here."""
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
                log('task %s failed:\n%s' % (name, traceback.format_exc()), xbmc.LOGERROR)
        log('task %s' % name)
        threading.Thread(target=run, name='eclipse_' + name).start()


def main():
    import xbmcgui
    import eclipse_host
    home = xbmcgui.Window(eclipse_host.HOME)
    eclipse_host.main(Tasks(home))


if __name__ == '__main__':
    main()
