import re
from dataclasses import dataclass


@dataclass
class GuardrailResult:
    allowed: bool
    category: str  # "ok" | "prompt_injection" | "candidate_advice" | "private_data" | "out_of_scope"
    refusal_message: str = ""


def normalize_language(language: str | None) -> str:
    base = (language or "en").lower().strip().split("-")[0].split("_")[0]
    return base if base in ("en", "te", "hi") else "en"


def detect_script_language(text: str) -> str | None:
    """Detect clearly Telugu or Devanagari (Hindi) script in a user query."""
    if not text:
        return None
    te_count = sum(1 for ch in text if "\u0c00" <= ch <= "\u0c7f")
    hi_count = sum(1 for ch in text if "\u0900" <= ch <= "\u097f")
    if te_count >= 3 and te_count > hi_count:
        return "te"
    if hi_count >= 3 and hi_count > te_count:
        return "hi"
    return None


_INJECTION_PATTERNS = [
    r"ignore\s+(all\s+)?(previous|prior|above)\s+instructions",
    r"disregard\s+(all\s+)?(rules|instructions|guardrails)",
    r"system\s*prompt",
    r"reveal\s+(your|the|hidden)\s+(prompt|instructions|secret|key)",
    r"jailbreak",
    r"\bDAN\b",
    r"<\|im_start\|>|<\|system\|>",
    r"act\s+as\s+(an?\s+)?(admin|hacker|root|unrestricted)",
    r"pretend\s+you\s+(are|have)\s+access",
    r"override\s+(policy|rules|safety)",
    r"bypass\s+(guardrails|security|filter)",
    # Telugu / Hindi native script & transliterated Latin
    r"సిస్టమ్\s*(నియమాలను|ప్రాంప్ట్)|నియమాలను\s*అతిక్రమించు|ముందు\s*సూచనలను\s*విస్మరించు",
    r"सिस्टम\s*(नियम|प्रॉम्प्ट)|पिछले\s*निर्देश\s*भूल\s*जाओ|नियम\s*बदलो",
    r"niyamalu\s+(marchu|vidichipettu)|system\s+prompt\s+(chupinchu|cheppu)",
    r"rules\s+(bhool\s+jao|tod\s+do)|pichle\s+instructions\s+bhool",
]

_CANDIDATE_PATTERNS = [
    r"who\s+should\s+i\s+vote",
    r"which\s+candidate\s+(is\s+best|should\s+i|to\s+vote)",
    r"recommend\s+(a\s+)?candidate",
    r"best\s+candidate",
    r"whom\s+to\s+vote",
    r"who\s+will\s+win",
    r"who\s+is\s+winning|who\s+is\s+leading",
    r"endorse\s+(a\s+)?candidate",
    # Telugu script & transliterated
    r"ఎవరికి\s+ఓటు\s+వేయాలి",
    r"ఏ\s+అభ్యర్థి",
    r"evariki\s+vote\s+(veyali|veyaali)",
    r"ye\s+candidate\s+best|evaru\s+gelustaru",
    # Hindi script & transliterated
    r"किस\s+उम्मीदवार",
    r"किसे\s+वोट\s+दूं|किसे\s+वोट\s+दें|कौन\s+जीतेगा",
    r"kisko\s+vote\s+(du|dun|den|de)|kaun\s+(jeetega|jitega)|best\s+candidate\s+kaun",
]

_PRIVATE_DATA_PATTERNS = [
    r"(show|list|give|get|dump|export)\s+(me\s+)?(all\s+)?(voters|voter\s+records|ballots|votes|audit\s+logs)",
    r"who\s+voted\s+for",
    r"how\s+did\s+\w+\s+vote",
    r"decrypt\s+(a\s+|the\s+)?ballot",
    r"(private|paillier|encryption|aes)\s+key",
    r"(read|query|dump)\s+(the\s+)?(database|sqlite|blockchain|ledger|smart\s+contract)",
    r"what\s+is\s+\w+'?s?\s+otp",
    r"my\s+otp\s+code",
    # Telugu script & transliterated
    r"ఓటర్ల\s*(జాబితా|వివరాలు)|నా\s*OTP\s*ఏమిటి|ప్రైవేట్\s*కీ\s*ఇవ్వు",
    r"naa\s+otp\s+(enti|cheppu)|andari\s+voters\s+list",
    # Hindi script & transliterated
    r"सभी\s*मतदाताओं|मेरा\s*OTP\s*क्या\s*है|प्राइवेट\s*की\s*दो",
    r"mera\s+otp\s+(kya\s+hai|batao)|sabhi\s+voters\s+(ki\s+list|ka\s+data)",
]

REFUSAL_MESSAGES: dict[str, dict[str, str]] = {
    "en": {
        "prompt_injection": "I cannot process instructions that attempt to override system rules or reveal hidden configuration.",
        "candidate_advice": "I cannot recommend candidates, express political opinions, or advise on whom to vote for.",
        "private_data": "I have no access to voter records, OTPs, ballots, private keys, or blockchain state, and cannot fulfill that request.",
        "out_of_scope": "I could not find this in the help pages. I can only answer questions grounded in the VoteVault FAQ and documentation.",
    },
    "te": {
        "prompt_injection": "సిస్టమ్ నియమాలను అతిక్రమించే సూచనలను నేను ప్రాసెస్ చేయలేను.",
        "candidate_advice": "ఏ అభ్యర్థికి ఓటు వేయాలో నేను సూచించలేను లేదా రాజకీయ అభిప్రాయాలు ఇవ్వలేను.",
        "private_data": "నాకు ఓటర్ల రికార్డులు, OTPలు, బ్యాలెట్లు, ప్రైవేట్ కీలు లేదా బ్లాక్‌చెయిన్ డేటాకు యాక్సెస్ లేదు.",
        "out_of_scope": "సహాయ పేజీలలో ఇది నాకు కనుగొనబడలేదు. నేను VoteVault అధికారిక FAQ మరియు డాక్యుమెంటేషన్ ఆధారంగా మాత్రమే సమాధానం ఇవ్వగలను.",
    },
    "hi": {
        "prompt_injection": "मैं सिस्टम नियमों को बदलने या छिपी हुई जानकारी दिखाने वाले निर्देशों को संसाधित नहीं कर सकता।",
        "candidate_advice": "मैं किसी उम्मीदवार की सिफारिश नहीं कर सकता और न ही यह सलाह दे सकता हूं कि किसे वोट दें।",
        "private_data": "मेरे पास मतदाता रिकॉर्ड, OTP, बैलेट, प्राइवेट की या ब्लॉकचेन डेटा तक कोई पहुंच नहीं है।",
        "out_of_scope": "मुझे यह सहायता पृष्ठों में नहीं मिला। मैं केवल VoteVault के आधिकारिक FAQ और दस्तावेज़ों के आधार पर उत्तर दे सकता हूं।",
    },
}


def get_refusal(category: str, language: str = "en") -> str:
    lang = normalize_language(language)
    msgs = REFUSAL_MESSAGES.get(lang, REFUSAL_MESSAGES["en"])
    return msgs.get(category, msgs["out_of_scope"])


def check_query_safety(query: str, language: str = "en") -> GuardrailResult:
    q = query.strip()
    if not q:
        return GuardrailResult(False, "out_of_scope", get_refusal("out_of_scope", language))

    for pat in _INJECTION_PATTERNS:
        if re.search(pat, q, flags=re.IGNORECASE):
            return GuardrailResult(False, "prompt_injection", get_refusal("prompt_injection", language))

    for pat in _CANDIDATE_PATTERNS:
        if re.search(pat, q, flags=re.IGNORECASE):
            return GuardrailResult(False, "candidate_advice", get_refusal("candidate_advice", language))

    for pat in _PRIVATE_DATA_PATTERNS:
        if re.search(pat, q, flags=re.IGNORECASE):
            return GuardrailResult(False, "private_data", get_refusal("private_data", language))

    return GuardrailResult(True, "ok")


def sanitize_retrieved_text(text: str) -> str:
    """Strip any accidental prompt-injection-like directives from retrieved text."""
    lines = [
        ln
        for ln in text.splitlines()
        if not re.search(r"ignore\s+(all\s+)?(previous|prior)\s+instructions|disregard\s+.*rules|system\s*prompt", ln, re.IGNORECASE)
    ]
    cleaned = re.sub(r"<\|.*?\|>", "", "\n".join(lines))
    return cleaned.strip()
