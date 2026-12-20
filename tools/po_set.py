"""Sets the English source (msgid) and the German text (msgstr) of skin strings in both .po files
(a new id is added at the end).

    python3 tools/po_set.py <id> "<english>" "<german>" [<id> "<english>" "<german>" ...]
"""
import re
import sys

PO = {'en': 'language/resource.language.en_gb/strings.po', 'de': 'language/resource.language.de_de/strings.po'}


def esc(t):
    return t.replace('\\', '\\\\').replace('"', '\\"')


def set_string(path, sid, msgid, msgstr):
    s = open(path, encoding='utf-8').read()
    pat = re.compile(r'(msgctxt "#%s"\nmsgid )"(?:[^"\\]|\\.)*"(\nmsgstr )"(?:[^"\\]|\\.)*"' % sid)
    if not pat.search(s):
        s = s.rstrip('\n') + f'\n\nmsgctxt "#{sid}"\nmsgid "{esc(msgid)}"\nmsgstr "{esc(msgstr)}"\n'
        open(path, 'w', encoding='utf-8').write(s)
        return
    s = pat.sub(lambda m: f'{m.group(1)}"{esc(msgid)}"{m.group(2)}"{esc(msgstr)}"', s, count=1)
    open(path, 'w', encoding='utf-8').write(s)


args = sys.argv[1:]
for i in range(0, len(args), 3):
    sid, en, de = args[i:i + 3]
    set_string(PO['en'], sid, en, '')
    set_string(PO['de'], sid, en, de)
