"""Display chapters without deleting or renaming the original lesson banks.

Original records remain in learn.py. Chapters have new progress IDs and retain
original section IDs, so an old pass is never reassigned to new content.
"""

from copy import deepcopy
from . import learn


def section(identifier, **changes):
    result = deepcopy(next(item for item in learn.HI if item["id"] == identifier))
    result.update(changes)
    return result


def chapter(identifier, title, parts):
    return dict(
        id=identifier,
        course="hi",
        kind="chapter",
        title=title,
        parts=parts,
        instructions="एक भाग पूरा करो, फिर Next से अगला भाग चुनो। Alt H से मदद लो।",
        letters="".join(
            dict.fromkeys(
                "".join(
                    p.get("letters", "") + "".join(p.get("units", [])) for p in parts
                )
            )
        ),
    )


HI_COURSE = [
    chapter("hi12-tour", "कीबोर्ड से पहचान", [section("hi-intro")]),
    chapter(
        "hi12-matras",
        "मात्रा और स्वर की राह",
        [
            section(
                "hi-matra-1",
                units=[
                    "को",
                    "कौ",
                    "के",
                    "कै",
                    "क्",
                    "का",
                    "कि",
                    "की",
                    "कु",
                    "कू",
                    "कृ",
                    "अ",
                ],
                title="मात्राएँ: सुनो और लिखो",
            ),
            section("hi-matra-2"),
            section("hi-swar"),
            section("hi-matra-ex"),
            section("hi-matra-games"),
        ],
    ),
    chapter(
        "hi12-first-letters",
        "क से ढ: अक्षरों की पहचान",
        [
            section(
                "hi-vyanjan-1",
                units=[
                    "क",
                    "ख",
                    "ग",
                    "घ",
                    "त",
                    "थ",
                    "द",
                    "ध",
                    "च",
                    "छ",
                    "ज",
                    "झ",
                    "ट",
                    "ठ",
                    "ड",
                    "ढ",
                ],
                title="क, त, च और ट के समूह",
            ),
            section("hi-vyanjan-2"),
            section("hi-vyanjan-ex"),
        ],
    ),
    chapter(
        "hi12-more-letters",
        "प से शब्दों की ओर",
        [
            section(
                "hi-vyanjan-3",
                units=[
                    "प",
                    "फ",
                    "ब",
                    "भ",
                    "म",
                    "न",
                    "य",
                    "र",
                    "ल",
                    "व",
                    "श",
                    "ष",
                    "स",
                    "ह",
                    "ङ",
                    "ञ",
                    "ण",
                ],
            ),
            section("hi-mix-ex"),
            section("hi-vyanjan-games"),
        ],
    ),
    chapter(
        "hi12-signs", "जोड़ और चिह्न", [section("hi-rules"), section("hi-rules-ex")]
    ),
    chapter("hi12-stories", "वाक्यों की यात्रा", [section("hi-text")]),
    chapter(
        "hi12-drills",
        "अभ्यास और दोहराई",
        [
            dict(
                id="hi-drill-matras",
                course="hi",
                stage="अभ्यास",
                title="मात्राओं का दोहराव",
                kind="guided",
                letters="कगतनमाािीुूेैोौं",
                instructions="सीखी हुई मात्राओं का अभ्यास। जो बोलूँ वही लिखो। गलती पर अक्षर और मात्रा अलग अलग समझाऊँगा।",
                units=[
                    "का", "कि", "की", "कु", "कू", "के", "कै", "को", "कौ", "कं",
                    "गा", "गि", "गी", "गु", "गू",
                    "ता", "ति", "ती",
                    "ना", "नि", "नी",
                    "मा", "मि", "मी",
                ],
            ),
            dict(
                id="hi-drill-confuse",
                course="hi",
                stage="अभ्यास",
                title="मिलते-जुलते अक्षर",
                kind="guided",
                letters="बवशषसटतडदठथढधचछजझकगणिीुूेैोौ",
                instructions="जो अक्षर या मात्रा एक जैसी लगती या सुनती है, उनका फर्क पहचानो। जो बोलूँ वही लिखो।",
                units=[
                    "ब", "व", "श", "ष", "स", "ट", "त", "ड", "द",
                    "ठ", "थ", "ढ", "ध", "च", "छ", "ज", "झ",
                    "कि", "की", "कु", "कू", "के", "कै", "ग", "ण",
                ],
            ),
            dict(
                id="hi-drill-words",
                course="hi",
                stage="अभ्यास",
                title="सीखे अक्षरों के शब्द",
                kind="exercise",
                letters="",
                instructions="अब तक सीखे अक्षरों और मात्राओं से बने शब्द। एक एक शब्द आराम से सही लिखो। Alt+R दोबारा सुनाएगा, Alt+S वर्तनी बताएगा।",
                words=[
                    "कदम", "कमर", "कमल", "नदी", "पानी", "दूध", "रोटी", "दाल",
                    "चावल", "नमक", "घर", "कुर्सी", "आदमी", "औरत", "बच्चा",
                    "सूरज", "चाँद", "तारा", "बादल", "बारिश", "फूल", "फल",
                    "आम", "केला", "सेब", "गाय", "भैंस", "बकरी", "कुत्ता",
                    "बिल्ली", "मछली", "हाथी", "शेर", "बाघ", "नहर", "पुल",
                    "गाँव", "शहर", "बाजार", "दुकान", "स्कूल", "मीठा", "गरम",
                    "चमकता", "बहती", "उड़ती", "खेलता", "पीती",
                ],
                gen=[("words", 8), ("words", 10), ("words", 12)],
            ),
            dict(
                id="hi-drill-sentences",
                course="hi",
                stage="अभ्यास",
                title="छोटे वाक्य",
                kind="exercise",
                letters="",
                instructions="सीखे हुए शब्दों के छोटे वाक्य। खाली जगह और दंड भी लिखो। Alt+R दोबारा सुनाएगा।",
                sentences=[
                    "मीना दूध पीती है।",
                    "श्याम स्कूल जाता है।",
                    "गाय घास खाती है।",
                    "नदी बहती है।",
                    "सूरज चमकता है।",
                    "आम मीठा है।",
                    "दाल गरम है।",
                    "बिल्ली दूध पीती है।",
                    "बच्चा खेल खेलता है।",
                    "चिड़िया उड़ती है।",
                ],
                gen=[("sentences", 2), ("sentences", 2), ("sentences", 3)],
            ),
            dict(
                id="hi-drill-review",
                course="hi",
                stage="अभ्यास",
                title="सब कुछ दोहराओ",
                kind="exercise",
                letters="कखगघचछजझटठडढतथदधनपफबभमयरलवशषसहािीुूेैोौं",
                instructions="पूरे पाठ्यक्रम की दोहराई। अक्षर, जोड़ और शब्द सब आएँगे। आराम से सही लिखो।",
                units=[
                    "का", "कि", "की", "कु", "कू", "के", "कै", "को", "कौ",
                    "ग", "घ", "च", "छ", "ज", "झ", "ट", "ठ", "ड", "ढ",
                    "त", "थ", "द", "ध", "न", "प", "फ", "ब", "भ", "म",
                    "य", "र", "ल", "व", "श", "ष", "स", "ह",
                ],
                gen=[("units", 8, 3), ("pairs", 8), ("groups", 4, 3), ("units", 6, 2)],
            ),
        ],
    ),
    # v20: user-requested expansion. New chapter ids and section ids only;
    # every earlier chapter, section id and progress record is untouched.
    chapter(
        "hi12-special-words",
        "खास शब्द और नियम",
        [
            section("hi-halant-1"),
            section("hi-halant-ex"),
            section("hi-ri-akshar"),
            section("hi-ri-para"),
            section("hi-do-swar"),
            section("hi-nukta-shabd"),
            section("hi-vyanjan-ann"),
            section("hi-au-visarga"),
        ],
    ),
    chapter(
        "hi12-create",
        "अपनी रचना",
        [
            section("hi-compose-intro"),
            section("hi-compose-letter"),
        ],
    ),
]

EN_TITLES = {
    "en-home-keys": "Home Row: First Steps",
    "en-home-ex": "Home Row: Word Trail",
    "en-home-games": "Home + Upper: Game Trail",
    "en-up-keys": "Upper Row: Reach and Return",
    "en-up-ex": "Home + Upper: Word Trail",
    "en-up-games": "Home + Upper: Rescue Games",
    "en-mix1-games": "Home + Upper: Challenge Trail",
}


def course(lang):
    if lang == "hi":
        return HI_COURSE
    result = deepcopy(learn.EN)
    for item in result:
        item["title"] = EN_TITLES.get(item["id"], item["title"])
    return result


def taught_consonants_hi():
    """Base consonants in the order the Hindi chapters teach them.

    Only single base aksharas from the authored chapter units: no matras,
    signs, or conjuncts, and nothing outside the taught inventory.
    """
    seen = []
    for ch in HI_COURSE:
        for part in ch.get("parts", []):
            for unit in part.get("units", []):
                if len(unit) != 1:
                    continue
                c = unit
                if not c.isalpha() or "\u093a" <= c <= "\u094d":
                    continue
                if c in seen or c in "अआइईउऊएऐओऔऋ":
                    continue
                seen.append(c)
    return "".join(seen)


def hi_trial_sentences():
    """Authored Hindi sentences usable for the sentence time trial."""
    for item in learn.HI:
        if item.get("id") == "hi-text":
            return list(item.get("sentences", []))
    return []
