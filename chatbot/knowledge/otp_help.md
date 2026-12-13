# OTP Authentication & Fallback FAQs

## Q: What is dual-channel OTP authentication?
After passing face verification, you must verify a 6-digit One-Time Password (OTP) sent to both your registered email address and your mobile phone via SMS (configurable to email, SMS, either, or both).

## Q: How are OTPs generated and stored?
OTPs are generated using a cryptographically secure pseudo-random number generator (CSPRNG) and stored in the database exclusively as salted PBKDF2-HMAC-SHA256 hashes. Plaintext OTPs are never stored in the database.

## Q: How long is an OTP valid and how many attempts do I have?
A standard login OTP is valid for 5 minutes (300 seconds), is single-use, and allows up to 3 verification attempts. In fallback mode (after 3 failed face attempts), a stricter policy applies: both email and SMS OTPs are mandatory, with a 3-minute (180-second) expiry and at most 2 verification attempts.

## Q: What is the OTP fallback flow and is it audited?
If your face verification fails 3 times, your account switches to the OTP-only fallback path. Every fallback request and verification is explicitly flagged in the audit log (`FALLBACK_TRIGGERED`, `FALLBACK_OTP_USED`) and is visible on the Electoral Authority Admin Dashboard.

## Q: Why did I get a rate-limit error when requesting an OTP?
To prevent abuse and SMS/email flooding, OTP requests are rate-limited per user and per IP address (default: 5 requests per 5-minute window). Wait a few minutes before requesting another code.

## Q: How do OTPs work in local development mode without Twilio or SMTP?
When `OTP_DEV_MOCK=true` in `.env`, the backend uses DEV console providers that print the generated 6-digit email and SMS OTPs directly to the backend terminal log so you can test the full flow without paid external services.

## Q: Will I receive OTP messages in my preferred language?
Yes. The backend stores your `preferred_language` (`en`, `te`, or `hi`) and formats both the email subject/body and SMS OTP text in that language.
