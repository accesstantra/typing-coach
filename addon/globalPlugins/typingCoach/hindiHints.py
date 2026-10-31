"""Short Hindi anchors. Rare letters use honest within-word examples.

Common consonants: codingmarble.com/ka-kha-ga; categories: IIT Bombay
Hindi Shabdamitra; script distinctions: Unicode chapter 12. Native voice
review is still needed. Anchors are not physical Inscript key mappings.
"""

ANCHORS = dict(
    zip(
        "क ख ग घ च छ ज झ ट ठ ड ढ त थ द ध न प फ ब भ म य र ल व श ष स ह".split(),
        "कबूतर खरगोश गमला घड़ी चम्मच छतरी जहाज़ झंडा टमाटर ठेला डमरू ढोलक तरबूज़ थरमस दरवाज़ा धनुष नाव पतंग फूल बत्तख भालू मछली याक रेल लट्टू वीणा शेर षट्कोण सेब हाथी".split(),
    )
)
ANCHORS.update(
    dict(
        zip(
            "अ आ इ ई उ ऊ ए ऐ ओ औ ऋ".split(),
            "अनार आम इमली ईख उल्लू ऊन एक ऐनक ओस औरत ऋषि".split(),
        )
    )
)
ANCHORS.update({"क्ष": "क्षितिज", "त्र": "त्रिशूल", "ज्ञ": "ज्ञानी", "श्र": "श्रमिक"})
WITHIN = {
    "ङ": "अङ्ग में ङ। यह अंग की पुरानी वर्तनी में आता है।",
    "ञ": "पञ्च में ञ। यह पंच की पुरानी वर्तनी में आता है।",
    "ण": "बाण में ण।",
    "ड़": "सड़क में ड़।",
    "ढ़": "पढ़ना में ढ़।",
    "ज़": "ज़मीन में ज़।",
    "क़": "क़लम में क़।",
    "ख़": "ख़बर में ख़।",
    "ग़": "ग़म में ग़।",
    "फ़": "फ़ोन में फ़।",
}


def anchor(target):
    from . import drills

    if target in ANCHORS:
        return ANCHORS[target] + " वाला " + target + " लिखो।"
    if target in WITHIN:
        return WITHIN[target] + " " + target + " लिखो।"
    if target in drills.MATRA_TO_SWAR:
        return (
            drills.hindi_char_name(target)
            + "। जैसे क के बाद यह मात्रा: "
            + "क"
            + target
            + "।"
        )
    signs = {
        "्": "हलंत। जैसे क् में क के बाद हलंत।",
        "ं": "अनुस्वार। जैसे अंग में बिंदी।",
        "ँ": "चंद्रबिंदु। जैसे माँ में।",
        "ः": "विसर्ग। जैसे दुःख में।",
        "़": "नुक्ता। जैसे ज़ में ज के नीचे बिंदी।",
        "।": "पूर्ण विराम। वाक्य का अंत।",
        ",": "अल्प विराम।",
        ".": "बिंदु।",
    }
    return signs.get(target, drills.hindi_char_name(target) + " लिखो।")
