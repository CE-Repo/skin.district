"""Takes over the settings saved under the names of before (moonrise.*), once: Startup.xml runs it while
Skin.HasSetting(eclipse.migrated) is not set, and it opens the start window when it is done.

RunScript(special://skin/scripts/eclipse_migrate.py)

It reads the skin's settings.xml (every setting is in there, also those with an add-on's id in their name) and sets each
one under its new name (eclipse.*). Paths into the skin that a setting holds (a widget with one of the skin's playlists)
follow the new file names. The old entries stay in the file, unused: Kodi cannot delete a setting.
"""
import xml.etree.ElementTree as ET

import xbmc
import xbmcvfs

SETTINGS = 'special://profile/addon_data/skin.eclipse/settings.xml'
DONE = 'eclipse.migrated'
OLD, NEW = 'moonrise', 'eclipse'
# settings the skin no longer has (hero.stay: a different one has that name now)
GONE = {'colour.strength', 'colour.scale2', 'colour.fanart.off', 'art.last2', 'hero.stay', 'hero.follow', 'hero.nofollow',
        'norain', 'hidetrailer', 'backdrop.blur', 'noartcolour', 'perfmode', 'reducemotion', 'animspeed', 'eveningaccent',
        'eve.accent', 'bedtime', 'title.logo', 'osd.logo'}


def read():
    """The saved settings: {id: value}; nothing on a new installation."""
    path = xbmcvfs.translatePath(SETTINGS)
    if not xbmcvfs.exists(path):
        return {}
    return {s.get('id'): s.text or '' for s in ET.parse(path).getroot().iter('setting') if s.get('id')}


def commands(saved):
    """The built-ins that set every old setting under its new name."""
    out = []
    for key, value in saved.items():
        name = key
        if key.startswith(OLD + '.'):
            if key[len(OLD) + 1:] in GONE:
                continue
            name = NEW + key[len(OLD):]
        new = value.replace(OLD, NEW) if 'special://skin/' in value else value
        if not value or value == 'false' or (name, new) == (key, value):
            continue
        if value == 'true':
            out.append('Skin.SetBool(%s)' % name)
        else:
            # quoted: commas, brackets and quotes inside survive Kodi's parameter split
            out.append('Skin.SetString(%s,"%s")' % (name, new.replace('\\', '\\\\').replace('"', '\\"')))
    # titles as text, chosen when the clearlogo was a setting to switch on
    if saved.get('eclipse.logo.default') == 'true' and saved.get(OLD + '.title.logo') != 'true':
        out.append('Skin.SetBool(eclipse.title.text)')
    if saved.get('eclipse.logo.default') == 'true':
        out.append('Skin.Reset(eclipse.logo.default)')
    return out


def main():
    try:
        todo = commands(read())
        for cmd in todo:
            xbmc.executebuiltin(cmd, True)
        xbmc.log('eclipse_migrate: %d settings taken over' % len(todo), xbmc.LOGINFO)
    except Exception as exc:  # the skin must start in any case
        xbmc.log('eclipse_migrate: failed (%s)' % exc, xbmc.LOGERROR)
    finally:
        xbmc.executebuiltin('Skin.SetBool(%s)' % DONE, True)
        xbmc.executebuiltin('ReplaceWindow(%s)' % xbmc.getInfoLabel('System.StartupWindow'))


if __name__ == '__main__':
    main()
