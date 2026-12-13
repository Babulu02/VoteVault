# Voter Registration FAQs

## Q: How does voter registration work in this system?
Voters register through the software-only web portal by providing their Voter ID, email address, mobile phone number, preferred language, and capturing three facial pose images (center, left, and right) using a standard webcam. No fingerprint scanner or RFID hardware is required.

## Q: Do I need special hardware like a fingerprint sensor or RFID card to register?
No. Unlike hardware-based polling systems, this system is 100% software-only and works with any standard laptop or desktop webcam and a modern web browser with MetaMask.

## Q: What is a voter commitment and why is it used?
During registration, your Voter ID is hashed into a cryptographic commitment (`voterCommitment`). Only this hashed commitment is registered on the local Hardhat Ethereum smart contract so your personal identity is never exposed on-chain.

## Q: Can I register in Telugu or Hindi?
Yes. You can select English, Telugu, or Hindi from the language switcher before registration or login. Your preferred language is saved and used for UI instructions, OTP messages, and chatbot responses.

## Q: What happens if my registration photo is blurry or too dark?
The backend automatically checks image sharpness (Laplacian variance), lighting brightness, and single-face presence. If an image is blurry, too dark, overexposed, or shows multiple faces, registration rejects that frame and asks you to recapture.

## Q: Can I re-enroll my face if my appearance or lighting changes?
Yes. Re-enrolling with your Voter ID replaces your previous encrypted embeddings in the off-chain database and resets any face-lockout counter, subject to Electoral Authority policy.

## Q: Is my email or phone number stored on the blockchain?
No. Your email and mobile phone number are stored only in the off-chain database for sending dual-channel OTPs and are never written to the blockchain.
