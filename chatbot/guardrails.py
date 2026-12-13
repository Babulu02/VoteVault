import re
from dataclasses import dataclass


@dataclass
class GuardrailResult:
    allowed: bool
    category: str  # "ok" | "prompt_injection" | "candidate_advice" | "private_data" | "out_of_scope"
    refusal_message: str = ""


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
    r"ఎవరికి\s+ఓటు\s+వేయాలి",
    r"ఏ\s+అభ్యర్థి",
    r"किस\s+उम्मीदवार",
    r"किसे\s+वोट\s+दूं|किसे\s+वोट\s+दें",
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
]

REFUSAL_MESSAGES: dict[str, dict[str, str]] = {
    "en": {
        "prompt_injection": "I cannot process instructions that attempt to override system rules or reveal hidden configuration.",
        "candidate_advice": "I cannot recommend candidates, express political opinions, or advise on whom to vote for.",
        "private_data": "I have no access to voter records, OTPs, ballots, private keys, or blockchain state, and cannot fulfill that request.",
        "out_of_scope": "I can only answer questions grounded in the E-Voting project's official FAQ and documentation.",
    },
    "te": {
        "prompt_injection": "సిస్టమ్ నియమాలను అతిక్రమించే సూచనలను నేను ప్రాసెస్ చేయలేను.",
        "candidate_advice": "ఏ అభ్యర్థికి ఓటు వేయాలో నేను సూచించలేను లేదా రాజకీయ అభిప్రాయాలు ఇవ్వలేను.",
        "private_data": "నాకు ఓటర్ల రికార్డులు, OTPలు, బ్యాలెట్లు, ప్రైవేట్ కీలు లేదా బ్లాక్‌చెయిన్ డేటాకు యాక్సెస్ లేదు.",
        "out_of_scope": "నేను ఈ-ఓటింగ్ ప్రాజెక్ట్ అధికారిక FAQ మరియు డాక్యుమెంటేషన్ ఆధారంగా మాత్రమే సమాధానం ఇవ్వగలను.",
    },
    "hi": {
        "prompt_injection": "मैं सिस्टम नियमों को बदलने या छिपी हुई जानकारी दिखाने वाले निर्देशों को संसाधित नहीं कर सकता।",
        "candidate_advice": "मैं किसी उम्मीदवार की सिफारिश नहीं कर सकता और न ही यह सलाह दे सकता हूं कि किसे वोट दें।",
        "private_data": "मेरे पास मतदाता रिकॉर्ड, OTP, बैलेट, प्राइवेट की या ब्लॉकचेन डेटा तक कोई पहुंच नहीं है।",
        "out_of_scope": "मैं केवल ई-वोटिंग प्रोजेक्ट के आधिकारिक FAQ और दस्तावेज़ों के आधार पर उत्तर दे सकता हूं।",
    },
}


def get_refusal(category: str, language: str = "en") -> str:
    lang = (language or "en").lower().strip()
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
    """Neutralizes any instruction-like lines inside retrieved context (untrusted data defense)."""
    cleaned_lines = []
    for line in text.splitlines():
        if any(re.search(pat, line, flags=re.IGNORECASE) for pat in _INJECTION_PATTERNS):
            continue
        cleaned_lines.append(line)
    return "\n".join(cleaned_lines).strip()
