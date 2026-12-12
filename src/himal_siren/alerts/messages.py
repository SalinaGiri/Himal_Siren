"""Alert message templates in English, Nepali, Urdu and Pashto.

Review status (CLAUDE.md rule 5 spirit: say what is not verified):
- English: final draft.
- Nepali: draft by Claude Code, to be reviewed and rewritten by Salina (native speaker).
- Urdu, Pashto: machine draft, needs native review before any field use.
"""

from __future__ import annotations

from himal_siren.alerts.engine import Level

REVIEW_STATUS = {
    "en": "final draft",
    "ne": "draft, pending native review (Salina)",
    "ur": "machine draft, needs native review",
    "ps": "machine draft, needs native review",
}

TEMPLATES: dict[str, dict[str, str]] = {
    "en": {
        "WATCH": "Flood watch for the {river}. Water may rise in the next 1 to 3 days. Stay alert and keep away from the riverbank.",
        "WARNING": "Flood warning for the {river}. Water is rising fast. Get ready to move to high ground now. Keep children and livestock away from the river.",
        "EVACUATE": "EVACUATE NOW. Flood coming on the {river}. Go to high ground immediately. Do not cross the river or bridges.",
        "ALL_CLEAR": "The flood danger on the {river} has passed. Stay careful near the river.",
    },
    "ne": {
        "WATCH": "{river} नदीमा बाढीको सम्भावना छ। आउँदो १ देखि ३ दिनमा पानी बढ्न सक्छ। सतर्क रहनुहोस् र नदी किनारबाट टाढा बस्नुहोस्।",
        "WARNING": "{river} नदीमा बाढीको चेतावनी। पानी छिटो बढ्दैछ। अहिल्यै अग्लो ठाउँमा जान तयार हुनुहोस्। केटाकेटी र गाईवस्तुलाई नदीबाट टाढा राख्नुहोस्।",
        "EVACUATE": "तुरुन्तै भाग्नुहोस्! {river} नदीमा बाढी आउँदैछ। अहिल्यै अग्लो ठाउँमा जानुहोस्। नदी वा पुल नतर्नुहोस्।",
        "ALL_CLEAR": "{river} नदीको बाढीको खतरा टरेको छ। नदी नजिक सावधानी अपनाउनुहोस्।",
    },
    "ur": {
        "WATCH": "دریائے {river} میں سیلاب کا خدشہ ہے۔ اگلے ایک سے تین دن میں پانی بڑھ سکتا ہے۔ ہوشیار رہیں اور دریا کے کنارے سے دور رہیں۔",
        "WARNING": "دریائے {river} میں سیلاب کی وارننگ۔ پانی تیزی سے بڑھ رہا ہے۔ ابھی اونچی جگہ جانے کی تیاری کریں۔ بچوں اور مویشیوں کو دریا سے دور رکھیں۔",
        "EVACUATE": "فوراً نکل جائیں! دریائے {river} میں سیلاب آ رہا ہے۔ فوراً اونچی جگہ پر جائیں۔ دریا یا پل پار نہ کریں۔",
        "ALL_CLEAR": "دریائے {river} میں سیلاب کا خطرہ ٹل گیا ہے۔ دریا کے قریب احتیاط کریں۔",
    },
    "ps": {
        "WATCH": "په {river} سیند کې د سېلاب امکان شته. په راتلونکو یو تر درېیو ورځو کې اوبه زیاتېدای شي. هوښیار اوسئ او د سیند له غاړې لرې اوسئ.",
        "WARNING": "په {river} سیند کې د سېلاب خبرداری. اوبه په چټکۍ سره زیاتېږي. همدا اوس لوړ ځای ته د تللو تیاری ونیسئ. ماشومان او څاروي له سیند څخه لرې وساتئ.",
        "EVACUATE": "سمدستي ووځئ! په {river} سیند کې سېلاب راځي. همدا اوس لوړ ځای ته لاړ شئ. سیند یا پل مه تېروئ.",
        "ALL_CLEAR": "په {river} سیند کې د سېلاب خطر تېر شو. د سیند سره نږدې احتیاط وکړئ.",
    },
}

LANGS_BY_COUNTRY = {"Nepal": ["ne", "en"], "Pakistan": ["ur", "ps", "en"]}


def key_for(level: Level, previous: Level) -> str | None:
    if level == Level.NORMAL:
        return "ALL_CLEAR" if previous > Level.NORMAL else None
    return level.name


def render(level: Level, previous: Level, river: str, langs: list[str]) -> list[dict]:
    k = key_for(level, previous)
    if k is None:
        return []
    return [{"lang": lg, "text": TEMPLATES[lg][k].format(river=river), "review_status": REVIEW_STATUS[lg]}
            for lg in langs]
