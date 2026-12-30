"""The settings with several options (Skin settings): a list to choose from.

RunScript(special://skin/scripts/district_choose.py,<control id of the row or tile>)

ROWS holds for each one its heading and its options: the label, and what the option stores. True / False: a switch of the
skin (Skin.HasSetting), a text: Skin.String, '' = nothing stored, the default. The rows show the chosen option with
$VAR[Dlg_Pick_<control id>] (Includes_Settings.xml), whose conditions belong to these options.
"""
import os
import sys

import xbmc
import xbmcgui

# the skin's scripts folder, for the helper module (Kodi does not always add it to sys.path)
SCRIPTS_DIR = os.path.dirname(os.path.abspath(__file__))
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
from district_common import builtin, loc, skin_string  # noqa: E402

# skin strings (language/*/strings.po)
S_OFF, S_BOTH, S_TEXT, S_LOGO, S_NOTHING, S_SECONDS = 31072, 31080, 31028, 31029, 31181, 31093


def seconds(name, default, *values):
    """times to choose from; the default is stored as nothing"""
    return [(S_OFF if value in ('off', '0') else value, {name: '' if value == default else value}) for value in values]


def title(prefix):
    text, none = prefix + '.text', prefix + '.notitle'
    return [(S_TEXT, {text: True, none: False}), (S_LOGO, {text: False, none: False}), (S_NOTHING, {text: False, none: True})]


def corner(name):
    return [(31165, {name: 'clock'}), (31375, {name: 'weather'}), (31172, {name: ''})]


def side(name):
    return [(31531, {name: 'left'}), (31533, {name: ''}), (31534, {name: 'right'})]


def fanart_size(name):
    return [(31698, {name: ''}), (31618, {name: 'Large'}), (31621, {name: 'ExtraLarge'}), (31622, {name: 'FullScreen'})]


def end_time(name):
    return [(31179, {name: ''}), (31180, {name: 'left'})]


def ground(name):
    return [(31994, {name: ''}), (31277, {name: 'full'}), (31318, {name: 'soft'}), (31993, {name: 'card'})]


ROWS = {
    # display
    '9500': (31026, [(S_TEXT, {'district.title.text': True}), (S_LOGO, {'district.title.text': False})]),
    '9521': (31055, [(S_OFF, {'district.watchedmarkers': 'off'}), (31691, {'district.watchedmarkers': 'unwatched'}),
                     (31301, {'district.watchedmarkers': 'watched'}), (S_BOTH, {'district.watchedmarkers': ''})]),
    '9546': (31511, [(S_OFF, {'district.spoiler': False, 'district.spoiler.img': False}),
                     (S_TEXT, {'district.spoiler': True, 'district.spoiler.img': False}),
                     (31513, {'district.spoiler': False, 'district.spoiler.img': True}),
                     (S_BOTH, {'district.spoiler': True, 'district.spoiler.img': True})]),
    '9563': (31963, [(S_OFF, {'district.plot.noscroll': True, 'district.tag.scroll': False}),
                     (31965, {'district.plot.noscroll': False, 'district.tag.scroll': False}),
                     (31966, {'district.plot.noscroll': True, 'district.tag.scroll': True}),
                     (S_BOTH, {'district.plot.noscroll': False, 'district.tag.scroll': True})]),
    # spotlight
    '9523': (31091, seconds('district.herorotate', '10', '0', '5', '10', '15', '30')),
    '9525': (31671, fanart_size('district.blurbg.spot')),
    '9524': (31626, fanart_size('district.blurbg.size')),
    '9529': (31703, fanart_size('district.blurbg.info')),
    '9531': (31706, [(31710, {'district.blurbg.blur': ''}), (31711, {'district.blurbg.blur': 'medium'}),
                     (31712, {'district.blurbg.blur': 'high'})]),
    # rain & snow
    '9516': (31339, [(31345, {'district.snow.density': 'low'}), (31520, {'district.snow.density': ''}),
                     (31347, {'district.snow.density': 'high'})]),
    '9517': (31349, [(31518, {'district.snow.speed': 'slow'}), (31520, {'district.snow.speed': ''}),
                     (31519, {'district.snow.speed': 'fast'})]),
    # Video OSD
    '9530': (31764, seconds('district.osdhide', '5', 'off', '3', '5', '10')),
    '9573': (31992, ground('district.osd.ground')),
    '9501': (31030, title('district.osd')),
    '9566': (31159, corner('district.osd.corner')),
    '9567': (31174, end_time('district.osd.time')),
    '9592': (31428, [(31431, {'district.osd.badgesup': True}), (31432, {'district.osd.badgesup': False})]),
    '9593': (31516, side('district.osd.badgealign')),
    '9594': (31601, [(31612, {'district.osd.badgesjoin': False}), (31613, {'district.osd.badgesjoin': True})]),
    # seek bar
    '9570': (31030, title('district.seek')),
    '9599': (31992, ground('district.seek.ground')),
    '9574': (31159, corner('district.seek.corner')),
    '9575': (31174, end_time('district.seek.time')),
    '9595': (31516, side('district.seek.badgealign')),
    # music OSD
    '9577': (31764, seconds('district.mosd.hide', '5', 'off', '3', '5', '10')),
    '9560': (31992, ground('district.mosd.ground')),
    '9578': (31030, [(S_TEXT, {'district.mosd.title': ''}), (S_LOGO, {'district.mosd.title': 'logo'}),
                     (S_NOTHING, {'district.mosd.title': 'none'})]),
    '9580': (31159, corner('district.mosd.corner')),
    '9581': (31174, end_time('district.mosd.time')),
    # tiles: icons of the ratings, runtime and year of the badges
    '9610': ((31876, 31878), [(31882, {'district.osd.ratings.color': True}), (31881, {'district.osd.ratings.color': False})]),
    '9621': ((31876, 31877), [(31882, {'district.ratings.color': True}), (31881, {'district.ratings.color': False})]),
    '9652': (31134, [(31418, {'district.runtime.minutes': False}), (31419, {'district.runtime.minutes': True})]),
    '9653': (31136, [(31157, {'district.pill.yearonly': False}), (31156, {'district.pill.yearonly': True})]),
}
# the lists with a preview, in a dialog of their own (Choice); for an OSD the name of its colours, as the colour picker's
PREVIEW = {'9573': 'osdown', '9560': 'mosdown', '9599': 'seekown', '9501': 'osdown', '9578': 'mosdown', '9570': 'seekown',
           '9500': '', '9521': '', '9546': '', '9524': '', '9525': '', '9529': ''}
# to be run after a choice
AFTER = {'9546': 'RunScript(special://skin/scripts/district_spoiler.py)'}


def text(label):
    return loc(label) if isinstance(label, int) else '%s %s' % (label, loc(S_SECONDS))


def chosen(row):
    """the number of the option in use; -1 for a mix no option stands for"""
    for num, (_label, values) in enumerate(ROWS[row][1]):
        if all(xbmc.getCondVisibility('Skin.HasSetting(%s)' % name) == value if isinstance(value, bool)
               else skin_string(name) == value for name, value in values.items()):
            return num
    return -1


def default(row):
    """the option of a row stored as text whose default is written out (from an earlier version): the one with nothing stored"""
    return next((num for num, (_label, values) in enumerate(ROWS[row][1]) if '' in values.values()), -1)


def store(values):
    for name, value in values.items():
        if value is True:
            builtin('Skin.SetBool(%s)' % name)
        elif value:
            builtin('Skin.SetString(%s,%s)' % (name, value))
        else:
            builtin('Skin.Reset(%s)' % name)


class Choice(xbmcgui.WindowXMLDialog):
    """script-district-choose.xml: the options with the preview of the one in focus; what Dialog().select() is without one"""
    HEADING, OPTIONS, CANCEL = 1, 50, 7
    heading, labels, now, picked = '', [], -1, -1

    def onInit(self):
        self.getControl(self.HEADING).setLabel(self.heading)
        items = [xbmcgui.ListItem(label) for label in self.labels]
        if self.now >= 0:
            items[self.now].select(True)
        options = self.getControl(self.OPTIONS)
        options.reset()
        options.addItems(items)
        options.selectItem(max(self.now, 0))
        self.setFocusId(self.OPTIONS)

    def onClick(self, control):
        if control == self.OPTIONS:
            self.picked = self.getControl(self.OPTIONS).getSelectedPosition()
        if control in (self.OPTIONS, self.CANCEL):
            self.close()


def with_preview(row, heading, labels, now):
    """the number of the option chosen, -1 for none. The two properties tell the dialog which preview it needs (Dlg_ChoosePreview)"""
    home = xbmcgui.Window(10000)
    home.setProperty('district.pick.set', PREVIEW[row])
    home.setProperty('district.pick.kind', row)
    dialog = Choice('script-district-choose.xml', os.path.dirname(SCRIPTS_DIR), 'default', '1080i')
    dialog.heading, dialog.labels, dialog.now = heading, labels, now
    dialog.doModal()
    return dialog.picked


def forget_preview(row):
    """once the dialog has faded out, or its colours would change before that; not when another one has opened meanwhile"""
    xbmc.sleep(400)
    home = xbmcgui.Window(10000)
    if home.getProperty('district.pick.kind') == row:
        home.clearProperty('district.pick.set')
        home.clearProperty('district.pick.kind')


def choose(row):
    heading, options = ROWS[row]
    heading = ': '.join(loc(part) for part in heading) if isinstance(heading, tuple) else loc(heading)
    now = chosen(row)
    if now < 0:
        now = default(row)
    labels = [text(label) for label, _values in options]
    if row in PREVIEW:
        choice = with_preview(row, heading, labels, now)
    else:
        choice = xbmcgui.Dialog().select(heading, labels, preselect=now)
    if choice < 0 or choice == now:
        return
    store(options[choice][1])
    if row in AFTER:
        builtin(AFTER[row])


if __name__ == '__main__':
    if len(sys.argv) > 1 and sys.argv[1] in ROWS:
        try:
            choose(sys.argv[1])
        finally:
            if sys.argv[1] in PREVIEW:
                forget_preview(sys.argv[1])
