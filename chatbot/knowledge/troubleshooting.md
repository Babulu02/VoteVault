# Troubleshooting FAQs

## Q: My browser says camera access failed. How do I fix it?
Ensure you granted webcam permissions to `http://127.0.0.1:5173` (or `localhost:5173`) in your browser, close any other application currently using the camera, and click "Start Camera" again.

## Q: MetaMask is not connecting or shows the wrong network. What should I do?
Install the MetaMask browser extension, add or switch to the local Hardhat development network (`RPC URL: http://127.0.0.1:8545`, `Chain ID: 31337`, Currency: `ETH`), and import one of the test accounts printed by `npx hardhat node`.

## Q: My face verification keeps failing due to lighting or pose mismatch. What can I do?
Sit in evenly lit front-facing lighting (avoid strong backlighting), keep only your face in the frame, and turn your head clearly left or right when prompted. If it fails 3 times, use the OTP fallback checkbox.

## Q: Why does the frontend show "Backend Health: Offline"?
Verify that the FastAPI backend is running on `http://127.0.0.1:8000` (`make backend` or `.\scripts\start_all.ps1`) and that `VITE_API_BASE_URL` in `.env` matches.

## Q: I get "Complete authentication before voting" when trying to cast a ballot. Why?
You must complete both face verification (or OTP fallback after lockout) and OTP verification before `/api/election/ballot/prepare` allows encrypting and preparing your ballot.

## Q: How do I verify my vote receipt after casting a ballot?
Copy the `Receipt Code` (`0x...`) returned after your MetaMask `castVote` transaction confirms, paste it into the "Verify Receipt On-Chain" section with the Election ID, and click "Verify Receipt" to query `EVoting.verifyReceipt()` on the smart contract.

## Q: What does "AlreadyVoted" or 409 Conflict mean?
Each voter has a unique per-(voter, election, position) `nullifierHash`. Once a ballot is prepared or cast for a position, any second attempt for the same position is rejected to enforce one-person-one-vote.
