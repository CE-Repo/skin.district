"""Subtitle and audio streams of the playing video for the OSD's two lists (Includes_OSD_District.xml).

Tasks of District's one Python instance (district_service.py), so opening the OSD or choosing a stream
starts no Python interpreter of its own:

    watch()           task "streams"     -- VideoOSD.xml <onload> (DS_PyRun)
    pick('audio:<i>') task "streampick"  -- play audio stream i (DS_PyRunClick)
    pick('sub:<i>')   task "streampick"  -- show subtitle i

watch runs while the video OSD is open: a second after it opened (the cast's moment,
district.osd.cast) and whenever the streams may have changed it stores them in Window(Home) properties

  district.osd.<audio|sub>.<n>.index / title / detail / flag / iscurrent   n = 1..MAX
  district.osd.<audio|sub>.count

title and detail are the two texts of a row, the language or the stream's own name and what tells it from
the others ("Deutsch" and "DTS-HD MA 5.1"): only as much detail as fits beside the title (texts).
flag is the name of a picture in media/district/flags, empty when the language is unknown or has none (flag).

It keeps both lists on the running stream while the user is not in them (show_playing).

It also keeps the OSD's rows Besetzung and Regie & Crew on their first item until the user moves in them
(RowStarts in district_common.py).

The lists hold MAX fixed items each that show those properties and hide when index is empty.
"""
import re
import sys

import xbmc
import xbmcgui
import xbmcvfs

# the skin's scripts folder, for the helper module (Kodi does not always add it to sys.path)
SCRIPTS_DIR = xbmcvfs.translatePath('special://skin/scripts/')
if SCRIPTS_DIR not in sys.path:
    sys.path.insert(0, SCRIPTS_DIR)
from district_common import RowStarts, info_labels, rpc  # noqa: E402

MAX = {'audio': 20, 'sub': 30}  # fixed items per list (Includes_OSD_District.xml, DSOSD_AudioSlots / DSOSD_SubSlots)
KEYS = {'audio': ('audiostreams', 'currentaudiostream'), 'sub': ('subtitles', 'currentsubtitle')}
FIELDS = ('index', 'title', 'detail', 'flag', 'iscurrent')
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
LISTS = {'audio': 7202, 'sub': 7201}  # the two lists; the first item of the subtitles is "off"
LIST_LABELS = ('$VAR[DSPy_SubsOn]', 'Container(7202).CurrentItem', 'Container(7202).NumItems',
               'Container(7201).CurrentItem', 'Container(7201).NumItems')
_playing = {}  # kind: the place (from 1) of the running stream among those stored, None = none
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
    'am': ('Amharic', 'Amharisch'), 'as': ('Assamese', 'Assamesisch'), 'ay': ('Aymara', 'Aymara'),
    'az': ('Azerbaijani', 'Aserbaidschanisch'), 'bi': ('Bislama', 'Bislama'), 'br': ('Breton', 'Bretonisch'),
    'ch': ('Chamorro', 'Chamorro'), 'co': ('Corsican', 'Korsisch'), 'dz': ('Dzongkha', 'Dzongkha'),
    'fj': ('Fijian', 'Fidschi'), 'fo': ('Faroese', 'Färöisch'), 'fy': ('Frisian', 'Friesisch'),
    'gd': ('Gaelic', 'Gälisch'), 'gn': ('Guarani', 'Guarani'), 'gu': ('Gujarati', 'Gujarati'),
    'ha': ('Hausa', 'Hausa'), 'ht': ('Haitian', 'Haitianisch'), 'ig': ('Igbo', 'Igbo'),
    'jv': ('Javanese', 'Javanisch'), 'kl': ('Greenlandic', 'Grönländisch'), 'km': ('Khmer', 'Khmer'),
    'kn': ('Kannada', 'Kannada'), 'ky': ('Kyrgyz', 'Kirgisisch'), 'lg': ('Ganda', 'Ganda'),
    'ln': ('Lingala', 'Lingala'), 'lo': ('Lao', 'Laotisch'), 'mg': ('Malagasy', 'Madagassisch'),
    'mh': ('Marshallese', 'Marshallesisch'), 'mi': ('Maori', 'Maori'), 'mn': ('Mongolian', 'Mongolisch'),
    'mr': ('Marathi', 'Marathi'), 'mt': ('Maltese', 'Maltesisch'), 'my': ('Burmese', 'Birmanisch'),
    'na': ('Nauru', 'Nauruisch'), 'ne': ('Nepali', 'Nepalesisch'), 'ny': ('Chichewa', 'Chichewa'),
    'oc': ('Occitan', 'Okzitanisch'), 'or': ('Odia', 'Odia'), 'pa': ('Punjabi', 'Pandschabi'),
    'ps': ('Pashto', 'Paschtu'), 'qu': ('Quechua', 'Quechua'), 'rm': ('Romansh', 'Rätoromanisch'),
    'rn': ('Rundi', 'Rundi'), 'rw': ('Kinyarwanda', 'Kinyarwanda'), 'sa': ('Sanskrit', 'Sanskrit'),
    'sd': ('Sindhi', 'Sindhi'), 'sg': ('Sango', 'Sango'), 'si': ('Sinhala', 'Singhalesisch'),
    'sm': ('Samoan', 'Samoanisch'), 'sn': ('Shona', 'Shona'), 'so': ('Somali', 'Somali'), 'ss': ('Swati', 'Swati'),
    'st': ('Sotho', 'Sotho'), 'su': ('Sundanese', 'Sundanesisch'), 'sw': ('Swahili', 'Suaheli'),
    'tg': ('Tajik', 'Tadschikisch'), 'ti': ('Tigrinya', 'Tigrinisch'), 'tk': ('Turkmen', 'Turkmenisch'),
    'tl': ('Filipino', 'Filipino'), 'tn': ('Tswana', 'Tswana'), 'to': ('Tongan', 'Tongaisch'),
    'uz': ('Uzbek', 'Usbekisch'), 'wo': ('Wolof', 'Wolof'), 'xh': ('Xhosa', 'Xhosa'), 'yo': ('Yoruba', 'Yoruba'),
    'zu': ('Zulu', 'Zulu'),
}
# codes Kodi has no two-letter one for
CODES = {'pob': 'pt-BR', 'cmn': 'zh', 'yue': 'zh', 'scc': 'sr', 'scr': 'hr', 'fil': 'tl'}
# media/district/flags: the flag of a language, and those of all countries, which a region in the code (pt-BR) asks for instead
FLAGS = {
    'af': 'za', 'ar': 'ae', 'be': 'by', 'bg': 'bg', 'bn': 'bd', 'bs': 'ba', 'ca': 'catalan', 'cs': 'cz', 'da': 'dk',
    'de': 'de', 'el': 'gr', 'en': 'gb', 'es': 'es', 'et': 'ee', 'eu': 'basque', 'fa': 'ir', 'fi': 'fi', 'fr': 'fr',
    'ga': 'ie', 'gl': 'galician', 'he': 'il', 'hi': 'in', 'hr': 'hr', 'hu': 'hu', 'hy': 'am', 'id': 'id', 'is': 'is',
    'it': 'it', 'ja': 'jp', 'ka': 'ge', 'kk': 'kz', 'ko': 'kr', 'lb': 'lu', 'lt': 'lt', 'lv': 'lv', 'mk': 'mk',
    'ml': 'in', 'ms': 'my', 'nb': 'no', 'nl': 'nl', 'nn': 'no', 'no': 'no', 'pl': 'pl', 'pt': 'pt', 'ro': 'ro',
    'ru': 'ru', 'sk': 'sk', 'sl': 'si', 'sq': 'al', 'sr': 'rs', 'sv': 'se', 'ta': 'in', 'te': 'in', 'th': 'th',
    'tr': 'tr', 'uk': 'ua', 'ur': 'pk', 'vi': 'vn', 'zh': 'cn', 'cy': 'gb-wls', 'la': 'va',
    'am': 'et', 'as': 'in', 'ay': 'bo', 'az': 'az', 'bi': 'vu', 'br': 'fr', 'ch': 'gu', 'co': 'fr', 'dz': 'bt',
    'fj': 'fj', 'fo': 'fo', 'fy': 'nl', 'gd': 'gb-sct', 'gn': 'py', 'gu': 'in', 'ha': 'ng', 'ht': 'ht', 'ig': 'ng',
    'jv': 'id', 'kl': 'gl', 'km': 'kh', 'kn': 'in', 'ky': 'kg', 'lg': 'ug', 'ln': 'cd', 'lo': 'la', 'mg': 'mg',
    'mh': 'mh', 'mi': 'nz', 'mn': 'mn', 'mr': 'in', 'mt': 'mt', 'my': 'mm', 'na': 'nr', 'ne': 'np', 'ny': 'mw',
    'oc': 'fr', 'or': 'in', 'pa': 'in', 'ps': 'af', 'qu': 'pe', 'rm': 'ch', 'rn': 'bi', 'rw': 'rw', 'sa': 'in',
    'sd': 'pk', 'sg': 'cf', 'si': 'lk', 'sm': 'ws', 'sn': 'zw', 'so': 'so', 'ss': 'sz', 'st': 'ls', 'su': 'id',
    'sw': 'tz', 'tg': 'tj', 'ti': 'er', 'tk': 'tm', 'tl': 'ph', 'tn': 'bw', 'to': 'to', 'uz': 'uz', 'wo': 'sn',
    'xh': 'za', 'yo': 'ng', 'zu': 'za',
}
REGIONS = dict.fromkeys((
    'ad ae af ag ai al am ao aq ar as at au aw ax az ba bb bd be bf bg bh bi bj bl bm bn bo bq br bs bt bv bw by bz '
    'ca cc cd cf cg ch ci ck cl cm cn co cr cu cv cw cx cy cz de dj dk dm do dz ec ee eg eh er es et fi fj fk fm fo '
    'fr ga gb gd ge gf gg gh gi gl gm gn gp gq gr gs gt gu gw gy hk hm hn hr ht hu id ie il im in io iq ir is it je '
    'jm jo jp ke kg kh ki km kn kp kr kw ky kz la lb lc li lk lr ls lt lu lv ly ma mc md me mf mg mh mk ml mm mn mo '
    'mp mq mr ms mt mu mv mw mx my mz na nc ne nf ng ni nl no np nr nu nz om pa pe pf pg ph pk pl pm pn pr ps pt pw '
    'py qa re ro rs ru rw sa sb sc sd se sg sh si sj sk sl sm sn so sr ss st sv sx sy sz tc td tf tg th tj tk tl tm '
    'tn to tr tt tv tw tz ua ug um us uy uz va vc ve vg vi vn vu wf ws xk ye yt za zm zw'
).split())
# Latin American Spanish, Chinese by its script
REGIONS.update({'419': 'mx', 'hans': 'cn', 'hant': 'tw'})
UNKNOWN = ('', 'und', 'unk', 'mis', 'zxx')
# what may stand behind the language in a stream's name ("German Forced", "Deutsch DTS-HD MA 5.1") while it still only says
# which language this is (named_code)
QUALIFIERS = frozenset((
    'forced erzwungen full voll complete komplett sdh cc hi default standard sub subs subtitle subtitles untertitel '
    'pgs sup srt subrip vobsub ass ssa audio ton dubbed dts hd hra ma x es ac aac lc he eac dd ddp dolby digital plus '
    'truehd atmos flac pcm lpcm opus mp core stereo mono surround uhd bd bluray blu ray dvd web dl remux').split())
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
TITLE_PX, DETAIL_PX = 27, 22
SEP = ' \u00b7 '


def player_id():
    for player in rpc('Player.GetActivePlayers') or []:
        if player.get('type') == 'video':
            return player.get('playerid')
    return None


def width(text, px):
    """About how wide a text is in the skin's font (Inter), a little on the wide side."""
    return px * sum(.33 if c in "iljI1.,:'\u00b7()/ ftr-" else .82 if c in 'mwMWOQGCDNHU@+&' else .61 for c in text)


def base_code(code):
    """The language of a stream's code without its region, in two letters where there are any."""
    base = CODES.get(code.lower(), code).replace('_', '-').partition('-')[0]
    return xbmc.convertLanguage(base, xbmc.ISO_639_1) or base.lower()


def named_code(stream):
    """The language a stream's name gives when it is nothing but that ("German Forced", not "English parts"), else ''."""
    words = re.findall(r'[^\W\d_]+', (stream.get('name') or '').lower())
    if not words or any(word not in QUALIFIERS for word in words[1:]):
        return ''
    codes = [iso for iso, names in LANGUAGES.items() if words[0] in (name.lower() for name in names)]
    return '' if base_code(stream.get('language') or '') in codes else next(iter(codes), '')


def correct_codes(streams):
    """Put right the wrong language codes of a file's streams (audio and subtitles together): "German Forced" with amh.
    As often it is the name that is wrong ("English TrueHD" with ger). So the name only counts if no other stream has
    the language of the code and one has that of the name, or if the code says nothing."""
    codes = [base_code(stream.get('language') or '') for stream in streams]
    for stream, code in zip(streams, codes):
        named = named_code(stream)
        if named and (code in UNKNOWN or codes.count(code) == 1 and named in codes):
            stream['language'] = named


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
    if name.lower() == base.lower():  # no name for it, Kodi gives the code back (qde, qaa: private use)
        name = name.upper()
    if len(region) == 2:
        name = '%s (%s)' % (name, region.upper())
    return name, iso.upper(), tuple(word.lower() for word in names)


def flag(code):
    """The flag of a stream's language code: that of its region if it names one, else of the language, '' = none."""
    base, *parts = CODES.get(code.lower(), code).lower().replace('_', '-').split('-')
    if base in UNKNOWN:
        return ''
    for part in reversed(parts):  # zh-Hant-HK: the region counts more than the script
        if part in REGIONS:
            return REGIONS[part] or part
    return FLAGS.get(xbmc.convertLanguage(base, xbmc.ISO_639_1) or base, '')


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
            'flag': flag(stream.get('language') or ''),
            'iscurrent': 'true' if current is not None and stream.get('index') == current else '',
        }
        for f in FIELDS:
            home.setProperty('district.osd.%s.%d.%s' % (kind, n, f), values[f])
    for n in range(len(streams) + 1, old + 1):
        for f in FIELDS:
            home.clearProperty('district.osd.%s.%d.%s' % (kind, n, f))
    home.setProperty('district.osd.%s.count' % kind, str(len(streams)))
    _playing[kind] = next((n for n, stream in enumerate(streams, 1)
                           if current is not None and stream.get('index') == current), None)


def load(home):
    pid = player_id()
    props = []
    for kind in ('audio', 'sub'):
        props += KEYS[kind]
    result = rpc('Player.GetProperties', {'playerid': pid, 'properties': props}) if pid is not None else {}
    correct_codes([stream for kind in ('audio', 'sub') for stream in result.get(KEYS[kind][0]) or []])
    for kind in ('audio', 'sub'):
        streams_key, current_key = KEYS[kind]
        current = (result.get(current_key) or {}).get('index')
        store(home, kind, result.get(streams_key) or [], current)


def show_playing(focused, subs_on, *places):
    """Put the lists on the running stream (or "off"), so that it is in view when a list opens; not the list the user
    is in. places: the values of LIST_LABELS after the first. Control.Move does not take the focus."""
    for kind, position, count in (('audio',) + places[:2], ('sub',) + places[2:]):
        place = _playing.get(kind)
        if kind == 'sub':  # "off" stands in front
            place = 1 if subs_on != '1' else place and place + 1
        if not place or str(LISTS[kind]) == focused or not position.isdigit() or not count.isdigit():
            continue
        position, count = int(position), int(count)
        if place != position and 0 < position <= count and place <= count:
            xbmc.executebuiltin('Control.Move(%d,%d)' % (LISTS[kind], place - position))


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
            osd_open, cast, signature, focused, *places = info_labels(*TICK_LABELS + LIST_LABELS + rows.labels)
            if osd_open != '1':
                break
            lists, places = places[:len(LIST_LABELS)], places[len(LIST_LABELS):]
            if places:
                rows.tick(places, focused)
            if cast and signature != seen:
                seen = signature
                load(home)
            show_playing(focused, *lists)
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
