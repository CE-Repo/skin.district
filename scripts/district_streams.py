"""Subtitle and audio streams of the playing video for the OSD's two lists (Includes_OSD_District.xml).

Tasks of District's one Python instance (district_service.py), so opening the OSD or choosing a stream
starts no Python interpreter of its own:

    watch()           task "streams"     -- VideoOSD.xml <onload> (DS_PyRun)
    pick('audio:<i>') task "streampick"  -- play audio stream i (DS_PyRunClick)
    pick('sub:<i>')   task "streampick"  -- show subtitle i

Run on its own it works as before: RunScript(special://skin/scripts/district_streams.py[,audio:<i>|sub:<i>]).

watch runs while the video OSD is open: a second after it opened (the cast's moment,
district.osd.cast) and whenever the streams may have changed it stores them in Window(Home) properties

  district.osd.<audio|sub>.<n>.index / title / detail / iscurrent   n = 1..MAX
  district.osd.<audio|sub>.count

title and detail are the two texts of a row, the language or the stream's own name and what tells it from
the others ("Deutsch" and "DTS-HD MA 5.1"): only as much detail as fits beside the title (texts).

It also keeps the OSD's rows Besetzung and Regie & Crew on their first item until the user moves in them
(RowStarts in district_common.py).

The lists hold MAX fixed items each that show those properties and hide when index is empty.
"""
import json
import sys

import xbmc
import xbmcgui
import xbmcvfs

# the skin's scripts folder, for the helper module (Kodi does not always add it to sys.path)
SCRIPTS_DIR = xbmcvfs.translatePath('special://skin/scripts/')
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
from district_common import RowStarts, info_labels  # noqa: E402

MAX = {'audio': 20, 'sub': 30}  # fixed items per list (Includes_OSD_District.xml, DSOSD_AudioSlots / DSOSD_SubSlots)
KEYS = {'audio': ('audiostreams', 'currentaudiostream'), 'sub': ('subtitles', 'currentsubtitle')}
FIELDS = ('index', 'title', 'detail', 'iscurrent')
LOCK = 'district.osd.streams.running'
FILE = 'district.osd.streams.file'  # the video the stored streams belong to
POLL = 0.5
# what changes when the streams or the current one change (as the plugin paths' reload did)
SIGNATURE = ('$INFO[Player.Filenameandpath]$INFO[Window(home).Property(district.streams)]'
             '$INFO[VideoPlayer.AudioLanguage]$INFO[VideoPlayer.AudioCodec]$INFO[VideoPlayer.AudioChannels]'
             '$INFO[VideoPlayer.SubtitlesLanguage]$INFO[VideoPlayer.SubtitlesEnabled,on,]')
# what a tick reads, in one info label call (each call takes Kodi's GUI lock): the OSD still open
# ($VAR[DSPy_OsdOpen], Includes_District.xml), the cast's moment, the signature
TICK_LABELS = ('$VAR[DSPy_OsdOpen]', 'Window(Home).Property(district.osd.cast)', SIGNATURE, 'System.CurrentControlId')
ROWS = (7100, 7110)  # Besetzung, Regie & Crew
_rows = {}  # 'file': the video the rows belong to, 'starts': its RowStarts, kept while the OSD opens and closes

# ISO 639-1: English, German. Kodi itself has the language names in English only
LANGUAGES = {
    'af': ('Afrikaans', 'Afrikaans'), 'ar': ('Arabic', 'Arabisch'), 'be': ('Belarusian', 'Belarussisch'),
    'bg': ('Bulgarian', 'Bulgarisch'), 'bn': ('Bengali', 'Bengalisch'), 'bs': ('Bosnian', 'Bosnisch'),
    'ca': ('Catalan', 'Katalanisch'), 'cs': ('Czech', 'Tschechisch'), 'cy': ('Welsh', 'Walisisch'),
    'da': ('Danish', 'Dänisch'), 'de': ('German', 'Deutsch'), 'el': ('Greek', 'Griechisch'),
    'en': ('English', 'Englisch'), 'es': ('Spanish', 'Spanisch'), 'et': ('Estonian', 'Estnisch'),
    'eu': ('Basque', 'Baskisch'), 'fa': ('Persian', 'Persisch'), 'fi': ('Finnish', 'Finnisch'),
    'fr': ('French', 'Französisch'), 'ga': ('Irish', 'Irisch'), 'gl': ('Galician', 'Galicisch'),
    'he': ('Hebrew', 'Hebräisch'), 'hi': ('Hindi', 'Hindi'), 'hr': ('Croatian', 'Kroatisch'),
    'hu': ('Hungarian', 'Ungarisch'), 'hy': ('Armenian', 'Armenisch'), 'id': ('Indonesian', 'Indonesisch'),
    'is': ('Icelandic', 'Isländisch'), 'it': ('Italian', 'Italienisch'), 'ja': ('Japanese', 'Japanisch'),
    'ka': ('Georgian', 'Georgisch'), 'kk': ('Kazakh', 'Kasachisch'), 'ko': ('Korean', 'Koreanisch'),
    'la': ('Latin', 'Latein'), 'lb': ('Luxembourgish', 'Luxemburgisch'), 'lt': ('Lithuanian', 'Litauisch'),
    'lv': ('Latvian', 'Lettisch'), 'mk': ('Macedonian', 'Mazedonisch'), 'ml': ('Malayalam', 'Malayalam'),
    'ms': ('Malay', 'Malaiisch'), 'nb': ('Norwegian', 'Norwegisch'), 'nl': ('Dutch', 'Niederländisch'),
    'nn': ('Norwegian', 'Norwegisch'), 'no': ('Norwegian', 'Norwegisch'), 'pl': ('Polish', 'Polnisch'),
    'pt': ('Portuguese', 'Portugiesisch'), 'ro': ('Romanian', 'Rumänisch'), 'ru': ('Russian', 'Russisch'),
    'sk': ('Slovak', 'Slowakisch'), 'sl': ('Slovenian', 'Slowenisch'), 'sq': ('Albanian', 'Albanisch'),
    'sr': ('Serbian', 'Serbisch'), 'sv': ('Swedish', 'Schwedisch'), 'ta': ('Tamil', 'Tamil'),
    'te': ('Telugu', 'Telugu'), 'th': ('Thai', 'Thailändisch'), 'tr': ('Turkish', 'Türkisch'),
    'uk': ('Ukrainian', 'Ukrainisch'), 'ur': ('Urdu', 'Urdu'), 'vi': ('Vietnamese', 'Vietnamesisch'),
    'zh': ('Chinese', 'Chinesisch'),
}
# codes Kodi has no two-letter one for
CODES = {'pob': 'pt-BR', 'cmn': 'zh', 'yue': 'zh', 'scc': 'sr', 'scr': 'hr'}
UNKNOWN = ('', 'und', 'unk', 'mis', 'zxx')
# Kodi's codec names -> as the skin writes them; the second name is for a row with little room
CODECS = {
    'aac': ('AAC',), 'aac_latm': ('AAC',), 'aac_lc': ('AAC-LC',), 'he_aac': ('HE-AAC',), 'he_aac_v2': ('HE-AAC v2',),
    'aac_ssr': ('AAC-SSR',), 'aac_ltp': ('AAC-LTP',), 'ac3': ('Dolby Digital', 'DD'), 'dolbydigital': ('Dolby Digital', 'DD'),
    'eac3': ('Dolby Digital Plus', 'DD+'), 'eac3_ddp_atmos': ('Dolby Digital Plus (Atmos)', 'DD+ Atmos'),
    'truehd': ('Dolby TrueHD', 'TrueHD'), 'truehd_atmos': ('Dolby TrueHD (Atmos)', 'TrueHD Atmos'),
    'dca': ('DTS',), 'dts': ('DTS',), 'dts_96_24': ('DTS 96/24',), 'dts_es': ('DTS-ES',), 'dts_express': ('DTS Express',),
    'dtshd': ('DTS-HD',), 'dtshd_ma': ('DTS-HD MA',), 'dtshd_hra': ('DTS-HD HRA',), 'dtshd_ma_x': ('DTS:X',),
    'dtshd_ma_x_imax': ('DTS:X',), 'alac': ('ALAC',), 'flac': ('FLAC',), 'pcm': ('PCM',), 'pcm_s16le': ('PCM',),
    'pcm_s24le': ('PCM',), 'pcm_bluray': ('LPCM',), 'wav': ('WAV',), 'wavpack': ('WavPack',),
    'ape': ("Monkey's Audio (APE)", 'APE'), 'mp1': ('MP1',), 'mp2': ('MP2',), 'mp3': ('MP3',), 'mp3float': ('MP3',),
    'ogg': ('Ogg Vorbis',), 'opus': ('Opus',), 'vorbis': ('Vorbis',), 'wmapro': ('WMA Pro',), 'wmav2': ('WMA',),
    'aif': ('AIFF',), 'aiff': ('AIFF',), 'aifc': ('AIFF-C',), 'avc': ('AVC',), 'cdda': ('CD Audio',),
    'ass': ('ASS',), 'dvb_subtitle': ('DVB-SUB',), 'dvb_teletext': ('DVB-Text',), 'dvd_subtitle': ('VobSub',),
    'hdmv_pgs_subtitle': ('PGS',), 'microdvd': ('MicroDVD',), 'mov_text': ('Timed Text',), 'mpl2': ('MPL2',),
    'realtext': ('RealText',), 'sami': ('SAMI',), 'srt': ('SubRip',), 'subrip': ('SubRip',), 'ssa': ('SSA',),
    'text': ('Text',), 'ttml': ('TTML',), 'vplayer': ('VPlayer',), 'webvtt': ('WebVTT',), 'xsub': ('XSUB',),
}
CHANNELS = {1: '1.0', 2: '2.0', 4: '4.0', 5: '5.0', 6: '5.1', 7: '6.1', 8: '7.1', 10: '9.1'}
# a row of the lists (Includes_OSD_District.xml, DSOSD_StreamRow): px for both texts, their font sizes
ROOM = 352
TITLE_PX, DETAIL_PX = 23, 19
SEP = ' \u00b7 '


def rpc(method, params):
    query = {'jsonrpc': '2.0', 'id': 1, 'method': method, 'params': params}
    try:
        return json.loads(xbmc.executeJSONRPC(json.dumps(query))).get('result')
    except Exception:
        return None


def player_id():
    for player in rpc('Player.GetActivePlayers', {}) or []:
        if player.get('type') == 'video':
            return player.get('playerid')
    return None


def width(text, px):
    """About how wide a text is in the skin's font (Inter), a little on the wide side."""
    return px * sum(.33 if c in "iljI1.,:'\u00b7()/ ftr-" else .82 if c in 'mwMWOQGCDNHU@+&' else .61 for c in text)


def language(code):
    """(name, tag, words) of a stream's language code, ger / deu / de / pt-BR: its name in the skin's language
    ('' = unknown), its short form (DE) and all names a stream may carry it by."""
    code = CODES.get(code.lower(), code)
    base, _, region = code.replace('_', '-').partition('-')
    if base.lower() in UNKNOWN:
        return '', '', ()
    iso = xbmc.convertLanguage(base, xbmc.ISO_639_1) or base.lower()
    names = LANGUAGES.get(iso) or (xbmc.convertLanguage(base, xbmc.ENGLISH_NAME) or base.upper(),) * 2
    name = names[xbmc.getLanguage(xbmc.ISO_639_1) == 'de']
    if len(region) == 2:
        name = '%s (%s)' % (name, region.upper())
    return name, iso.upper(), tuple(word.lower() for word in names)


def shortened(text, px, room):
    """The text, cut with an ellipsis when it is wider than room."""
    if width(text, px) <= room:
        return text
    while text and width(text + '\u2026', px) > room:
        text = text[:-1].rstrip()
    return text + '\u2026'


def texts(kind, stream):
    """(title, detail) of a stream's row: the first detail that fits beside the title.

    The title is the stream's own name (audio) or its language (subtitles, and audio without a name). A name that
    does not say the language keeps its short form in the detail; a long one stands behind the language itself."""
    name = (stream.get('name') or '').strip()
    lang, tag, words = language(stream.get('language') or '')
    codecs = CODECS.get(stream.get('codec') or '', (stream.get('codec') or '',))
    lower = name.lower()
    named = not lang or any(word in lower for word in words)
    sound, short = '', False
    if kind == 'audio':
        channels = stream.get('channels') or 0
        channels = CHANNELS.get(channels, '%s ch' % channels if channels else '')
        if name and any(codec and codec.lower() in lower for codec in codecs):  # a name like "DTS-HD MA 5.1"
            if named:
                codecs, channels = ('',), '' if channels in name else channels
            else:
                name = ''
        sound = channels
        codecs = [' '.join(filter(None, (codec, channels))) for codec in codecs]
        short = not name or named or width(name, TITLE_PX) + width(tag, DETAIL_PX) <= ROOM
    if kind == 'audio' and short:
        title = name or lang or xbmc.getLocalizedString(13205)
        tags = ('',) if named or not name else (tag, '')
        details = [SEP.join(filter(None, (t, codec))) for t in tags for codec in codecs] + [tag if len(tags) > 1 else sound]
    elif named:
        title, details = name or xbmc.getLocalizedString(13205), [codecs[0]]
    else:
        title = lang
        details = [SEP.join(filter(None, (name, codecs[0]))),
                   shortened(name, DETAIL_PX, ROOM - width(title, TITLE_PX)) if name else '']
    room = ROOM - width(title, TITLE_PX)
    return title, next((detail for detail in details if width(detail, DETAIL_PX) <= room), '')


def store(home, kind, streams, current):
    old = home.getProperty('district.osd.%s.count' % kind)
    old = int(old) if old.isdigit() else MAX[kind]
    streams = streams[:MAX[kind]]
    for n, stream in enumerate(streams, 1):
        title, detail = texts(kind, stream)
        values = {
            'index': str(stream.get('index', '')),
            'title': title,
            'detail': detail,
            'iscurrent': 'true' if current is not None and stream.get('index') == current else '',
        }
        for f in FIELDS:
            home.setProperty('district.osd.%s.%d.%s' % (kind, n, f), values[f])
    for n in range(len(streams) + 1, old + 1):
        for f in FIELDS:
            home.clearProperty('district.osd.%s.%d.%s' % (kind, n, f))
    home.setProperty('district.osd.%s.count' % kind, str(len(streams)))


def load(home):
    pid = player_id()
    props = []
    for kind in ('audio', 'sub'):
        props += KEYS[kind]
    result = rpc('Player.GetProperties', {'playerid': pid, 'properties': props}) if pid is not None else None
    result = result or {}
    for kind in ('audio', 'sub'):
        streams_key, current_key = KEYS[kind]
        current = (result.get(current_key) or {}).get('index')
        store(home, kind, result.get(streams_key) or [], current)


def watch():
    home = xbmcgui.Window(10000)
    if home.getProperty(LOCK):
        return
    home.setProperty(LOCK, '1')
    try:
        monitor = xbmc.Monitor()
        seen = None
        # another video than last time: no streams of the old one during the first second
        playing = xbmc.getInfoLabel('Player.Filenameandpath')
        if home.getProperty(FILE) != playing:
            home.setProperty(FILE, playing)
            for kind in MAX:
                store(home, kind, [], None)
        if _rows.get('file') != playing:  # another video: its rows start at their first item
            _rows.update(file=playing, starts=RowStarts(ROWS))
        rows = _rows['starts']
        while not monitor.abortRequested():
            osd_open, cast, signature, focused, *places = info_labels(*TICK_LABELS + rows.labels)
            if osd_open != '1':
                break
            if places:
                rows.tick(places, focused)
            if cast and signature != seen:
                seen = signature
                load(home)
            if monitor.waitForAbort(POLL):
                break
    finally:
        home.clearProperty(LOCK)


def choose(kind, index):
    pid = player_id()
    if pid is None:
        return
    if kind == 'audio':
        rpc('Player.SetAudioStream', {'playerid': pid, 'stream': index})
    else:
        rpc('Player.SetSubtitle', {'playerid': pid, 'subtitle': index, 'enable': True})
    load(xbmcgui.Window(10000))


def pick(value):
    """A stream chosen in a list: value is audio:<i> or sub:<i>."""
    kind, _, index = value.partition(':')
    if kind in MAX and index.isdigit():
        choose(kind, int(index))


def main(args):
    if args:
        pick(args[0])
    else:
        watch()


if __name__ == '__main__':
    main(sys.argv[1:])
