"""Asks whether to install the add-on for the suggestions of the keyboard and switch it on.
RunScript(special://skin/scripts/district_keyboard.py)     once, when the keyboard first opens
RunScript(special://skin/scripts/district_keyboard.py,on)  the switch in the skin settings
"""
import os
import sys

import xbmc
import xbmcgui

# Kodi does not always add this folder to sys.path
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
from district_common import builtin, loc, rpc  # noqa: E402

ADDON = 'plugin.program.autocompletion'
ASKED = 'district.kb.asked'
KEYBOARD, YESNO, PROGRESS = 10103, 10100, 10101


def state():
    """True / False: switched on or not, None: not installed"""
    return rpc('Addons.GetAddonDetails', {'addonid': ADDON, 'properties': ['enabled']}).get('addon', {}).get('enabled')


def wait(monitor, seconds, done):
    """Whether done() came true in time."""
    for _ in range(int(seconds * 5)):
        if done():
            return True
        if monitor.waitForAbort(0.2):
            break
    return False


def kodi_asks():
    """Kodi's own question before a download"""
    return xbmcgui.getCurrentWindowDialogId() == YESNO and loc(24101) in xbmc.getInfoLabel('Control.GetLabel(9)')


def switch_on(monitor, installed):
    if installed:
        rpc('Addons.SetAddonEnabled', {'addonid': ADDON, 'enabled': True})
        return wait(monitor, 5, state)
    xbmc.executebuiltin('InstallAddon(%s)' % ADDON)  # comes back only after the download, so it is not waited for
    if not wait(monitor, 10, kodi_asks):  # no repository has it
        return False
    builtin('SendClick(%d,11)' % YESNO)  # was answered just now
    monitor.waitForAbort(2)
    wait(monitor, 300, lambda: state() or xbmcgui.getCurrentWindowDialogId() not in (YESNO, PROGRESS))
    return wait(monitor, 3, state)


def keyboard_ready(monitor):
    """once it has opened; never over a password (310: the button that shows it)"""
    return (not monitor.waitForAbort(0.5) and xbmcgui.getCurrentWindowDialogId() == KEYBOARD
            and not xbmc.getCondVisibility('Control.IsVisible(310)'))


def main(args):
    monitor = xbmc.Monitor()
    if args[:1] == ['on']:
        builtin('Skin.Reset(district.kb.nosuggest)')
    elif not keyboard_ready(monitor):
        return
    now = state()
    if now:
        return
    installed = now is not None
    if not xbmcgui.Dialog().yesno(loc(31862), '%s[CR][CR]%s' % (loc(31092), loc(31160 if installed else 31110)),
                                  nolabel=loc(106), yeslabel=loc(24022 if installed else 24038)):
        builtin('Skin.SetBool(%s)' % ASKED)
    elif switch_on(monitor, installed):
        builtin('Skin.SetBool(%s)' % ASKED)
    else:  # asked again next time
        xbmcgui.Dialog().notification(loc(31862), loc(31177), xbmcgui.NOTIFICATION_WARNING, 5000)


if __name__ == '__main__':
    main(sys.argv[1:])
