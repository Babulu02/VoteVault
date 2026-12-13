OTP_TEMPLATES: dict[str, dict[str, str]] = {
    "en": {
        "email_subject": "E-Voting Verification OTP",
        "email_body": "Your verification code is {code}. It expires in {ttl} seconds. Do not share this code.",
        "sms_body": "E-Voting OTP: {code} (valid for {ttl}s).",
    },
    "te": {
        "email_subject": "ఈ-ఓటింగ్ ధృవీకరణ OTP",
        "email_body": "మీ ధృవీకరణ కోడ్ {code}. ఇది {ttl} సెకన్లలో గడువు ముగుస్తుంది. ఈ కోడ్‌ను ఎవరితోనూ పంచుకోకండి.",
        "sms_body": "ఈ-ఓటింగ్ OTP: {code} ({ttl} సెకన్లు చెల్లుబాటు).",
    },
    "hi": {
        "email_subject": "ई-वोटिंग सत्यापन OTP",
        "email_body": "आपका सत्यापन कोड {code} है। यह {ttl} सेकंड में समाप्त हो जाएगा। इसे किसी के साथ साझा न करें।",
        "sms_body": "ई-वोटिंग OTP: {code} ({ttl} सेकंड के लिए मान्य)।",
    },
}


def format_otp_messages(language: str | None, code: str, ttl: int) -> dict[str, str]:
    lang = (language or "en").lower().strip()
    tmpl = OTP_TEMPLATES.get(lang, OTP_TEMPLATES["en"])
    return {
        "email_subject": tmpl["email_subject"],
        "email_body": tmpl["email_body"].format(code=code, ttl=ttl),
        "sms_body": tmpl["sms_body"].format(code=code, ttl=ttl),
    }
