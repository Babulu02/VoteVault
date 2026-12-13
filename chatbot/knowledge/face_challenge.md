# Multi-Pose Face Challenge FAQs

## Q: How does the randomized face challenge work?
When you start face verification, the server generates a random permutation of three head poses—for example, `["left", "center", "right"]`—along with a unique cryptographic nonce and a short 90-second expiration timer. You must perform and capture each pose in the exact requested order.

## Q: Why does the system ask me to turn my head in a random order?
Randomized head-pose challenges provide active liveness detection. By requiring a fresh random sequence of yaw angles (`left`, `center`, `right`) tied to a one-time nonce, the system blocks static photo spoofing and pre-recorded video replay attacks.

## Q: How does the system detect which way my head is turned?
The backend uses MediaPipe facial landmarks combined with 3D-to-2D perspective-n-point (`solvePnP`) head-pose estimation to measure your head yaw angle in degrees and verify it matches the requested pose.

## Q: Which face recognition model is used to match my face?
The system uses InsightFace (ArcFace) to extract a 512-dimensional normalized face embedding and compares it against your off-chain encrypted embeddings using cosine similarity.

## Q: Can I reuse a previous challenge nonce or submit frames out of order?
No. Each challenge nonce is single-use and expires after 90 seconds. Replayed nonces, expired challenges, or frames submitted in the wrong pose order are immediately rejected and logged in the audit table.

## Q: What happens if I fail the face challenge 3 times?
After 3 failed face verification attempts, face authentication is locked for your account and the system automatically triggers the logged OTP fallback path so you can still authenticate securely using dual-channel OTP.

## Q: Are my webcam frames saved on the server?
No. By default (`BIOMETRIC_DEBUG_SAVE_IMAGES=false`), raw webcam frames are processed in memory and discarded immediately after extracting and encrypting the face embedding.
