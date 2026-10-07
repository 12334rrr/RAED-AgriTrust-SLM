"""One-off audit: why did the garbage filter drop 2.84M AGRIS records?

Samples AGRIS ODS files, reconstructs records, and shows which records the
current is_garbage() drops, with the exact trigger token. Expect a mass of
false positives: GARBAGE_TOKEN [A-Za-z0-9-]{10,} matches ordinary long ENGLISH
words like "agricultural" (12), "development" (11), "sustainability".
"""

import glob
import re
import sys

sys.path.insert(0, "src")
spec_src = open("scripts/build_knowledge_base.py", encoding="utf-8").read().replace(
    'if __name__ == "__main__":', "if False:")
g = {"__file__": "scripts/build_knowledge_base.py"}
exec(compile(spec_src, "bkb", "exec"), g)
clean, is_garbage, GARBAGE_TOKEN = g["clean"], g["is_garbage"], g["GARBAGE_TOKEN"]

rec_re = re.compile(r'<dctypes:BibliographicResource xml:id="([^"]+)">(.*?)</dctypes:BibliographicResource>', re.S)
title_re = re.compile(r"<dc:title>(.*?)</dc:title>", re.S)
desc_re = re.compile(r"<dc:description>(.*?)</dc:description>", re.S)

dropped = kept = 0
examples = []
triggers: dict[str, int] = {}
for f in sorted(glob.glob("data/raw/external/agris_ods/*.xml"))[:8]:
    xml = open(f, encoding="utf-8", errors="replace").read()
    for rid, body in rec_re.findall(xml):
        t = title_re.search(body)
        d = desc_re.search(body)
        title = re.sub(r"<[^>]+>", " ", t.group(1)) if t else ""
        desc = re.sub(r"<[^>]+>", " ", d.group(1)) if d else ""
        c = clean((title.strip() + ". " + desc.strip()).strip())
        if len(c) < 10 or len(c) > 2000:
            continue
        if is_garbage(c):
            dropped += 1
            mt = GARBAGE_TOKEN.search(re.sub(r"https?://\S+", "", c))
            if mt:
                triggers[mt.group(0)] = triggers.get(mt.group(0), 0) + 1
            if len(examples) < 5:
                examples.append(c[:140])
        else:
            kept += 1

print("dropped:", dropped, "kept:", kept)
print("top trigger tokens:", sorted(triggers.items(), key=lambda x: -x[1])[:12])
for e in examples:
    print("DROPPED:", e)
