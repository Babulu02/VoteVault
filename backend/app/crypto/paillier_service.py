import hashlib
import json
import secrets
from pathlib import Path
from typing import Any

from phe import paillier

from app.config import ROOT_DIR, settings


class PaillierService:
    """Manages Paillier keypairs, ballot encryption, homomorphic tallying, and total-only decryption."""

    def __init__(self, key_dir: Path | None = None, key_bits: int | None = None) -> None:
        self._explicit_key_dir = key_dir is not None
        self.key_dir = key_dir or (ROOT_DIR / "data" / "paillier_keys")
        self.key_bits = key_bits or getattr(settings, "paillier_key_bits", 1024)
        self._public_key: paillier.PaillierPublicKey | None = None
        self._private_key: paillier.PaillierPrivateKey | None = None

    def ensure_keys(self) -> tuple[paillier.PaillierPublicKey, paillier.PaillierPrivateKey]:
        if self._public_key is not None and self._private_key is not None:
            return self._public_key, self._private_key

        # 1. Load from environment variables if configured
        if settings.paillier_n and settings.paillier_p and settings.paillier_q:
            pub = paillier.PaillierPublicKey(n=int(settings.paillier_n))
            priv = paillier.PaillierPrivateKey(pub, p=int(settings.paillier_p), q=int(settings.paillier_q))
            self._public_key, self._private_key = pub, priv
            return pub, priv

        # 2. Load from Render secret file (e.g. /etc/secrets/paillier_private_key.json)
        secret_file = (settings.paillier_private_key_file or "").strip()
        if secret_file:
            sf_path = Path(secret_file)
            if not sf_path.exists():
                raise RuntimeError(f"Configured PAILLIER_PRIVATE_KEY_FILE not found: {secret_file}")
            data = json.loads(sf_path.read_text(encoding="utf-8"))
            pub = paillier.PaillierPublicKey(n=int(data["n"]))
            priv = paillier.PaillierPrivateKey(pub, p=int(data["p"]), q=int(data["q"]))
            self._public_key, self._private_key = pub, priv
            return pub, priv

        # 3. In production, refuse to fall back to local disk under backend/data
        if settings.app_env.lower() == "production" and not self._explicit_key_dir:
            raise RuntimeError(
                "Paillier keys must be provided via PAILLIER_N/PAILLIER_P/PAILLIER_Q or PAILLIER_PRIVATE_KEY_FILE in production"
            )

        self.key_dir.mkdir(parents=True, exist_ok=True)
        pub_path = self.key_dir / "public_key.json"
        priv_path = self.key_dir / "private_key.json"

        if pub_path.exists() and priv_path.exists():
            pub_data = json.loads(pub_path.read_text(encoding="utf-8"))
            priv_data = json.loads(priv_path.read_text(encoding="utf-8"))
            pub = paillier.PaillierPublicKey(n=int(pub_data["n"]))
            priv = paillier.PaillierPrivateKey(pub, p=int(priv_data["p"]), q=int(priv_data["q"]))
            self._public_key, self._private_key = pub, priv
            return pub, priv

        pub, priv = paillier.generate_paillier_keypair(n_length=self.key_bits)
        pub_path.write_text(json.dumps({"n": str(pub.n), "g": str(pub.g)}), encoding="utf-8")
        priv_path.write_text(json.dumps({"p": str(priv.p), "q": str(priv.q)}), encoding="utf-8")
        self._public_key, self._private_key = pub, priv
        return pub, priv

    def get_public_key_dict(self) -> dict[str, str]:
        pub, _ = self.ensure_keys()
        return {"n": str(pub.n), "g": str(pub.g)}

    def encrypt_ballot(self, candidate_index: int, num_candidates: int) -> dict[str, Any]:
        """Encrypts a one-hot vote vector [E(0), ..., E(1), ..., E(0)] with Paillier HE."""
        if candidate_index < 0 or candidate_index >= num_candidates:
            raise ValueError(f"Invalid candidate_index {candidate_index} for {num_candidates} candidates")

        pub, _ = self.ensure_keys()
        ciphertexts: list[str] = []
        for idx in range(num_candidates):
            vote_val = 1 if idx == candidate_index else 0
            enc = pub.encrypt(vote_val)
            ciphertexts.append(str(enc.ciphertext()))

        canonical = json.dumps({"n": str(pub.n), "ciphertexts": ciphertexts}, separators=(",", ":"))
        ct_hash = "0x" + hashlib.sha256(canonical.encode("utf-8")).hexdigest()
        return {
            "ciphertexts": ciphertexts,
            "ciphertext_hash": ct_hash,
            "canonical_payload": canonical,
        }

    def homomorphic_sum_and_decrypt(
        self,
        ballot_vectors: list[list[str]],
        num_candidates: int,
    ) -> dict[str, Any]:
        """Homomorphically sums encrypted ballots per candidate and decrypts ONLY the final totals."""
        pub, priv = self.ensure_keys()
        if not ballot_vectors:
            counts = [0] * num_candidates
        else:
            agg: list[paillier.EncryptedNumber] = [pub.encrypt(0) for _ in range(num_candidates)]
            for vec in ballot_vectors:
                if len(vec) != num_candidates:
                    raise ValueError("Ballot vector length mismatch")
                for idx, ct_str in enumerate(vec):
                    enc_num = paillier.EncryptedNumber(pub, int(ct_str))
                    agg[idx] = agg[idx] + enc_num
            counts = [int(priv.decrypt(total_ct)) for total_ct in agg]

        tally_canonical = json.dumps({"counts": counts}, separators=(",", ":"))
        tally_hash = "0x" + hashlib.sha256(tally_canonical.encode("utf-8")).hexdigest()
        return {
            "counts": counts,
            "tally_hash": tally_hash,
        }

    # --- Optional Stretch Goal: 2-of-2 Split-Key Tally Decryption ---
    def split_private_key_shares(self) -> tuple[dict[str, str], dict[str, str]]:
        """Splits the Paillier secret exponent into 2 additive shares (mod phi(n)) for EA + Auditor."""
        pub, priv = self.ensure_keys()
        phi = (priv.p - 1) * (priv.q - 1)
        share_1 = secrets.randbelow(phi)
        share_2 = (phi - share_1) % phi
        # Note: For demonstration of additive secret sharing over Z_phi(n):
        # share_1 + share_2 == 0 (mod phi), whereas for decryption exponent d = lambda:
        lam = priv.p - 1 if priv.p == priv.q else (priv.p - 1) * (priv.q - 1)
        s1 = secrets.randbelow(lam)
        s2 = (lam - s1) % lam
        # Wait: to reconstruct lambda = (s1 + s2) mod lam, we want s1 + s2 == lambda:
        s1 = secrets.randbelow(lam)
        s2 = lam - s1
        return (
            {"holder": "ElectoralAuthority", "share": str(s1), "n": str(pub.n)},
            {"holder": "IndependentAuditor", "share": str(s2), "n": str(pub.n)},
        )

    def decrypt_with_split_shares(
        self,
        ciphertext_int: int,
        share_1: int,
        share_2: int,
    ) -> int:
        """Reconstructs the decryption exponent from 2-of-2 shares to decrypt an aggregate tally."""
        pub, priv = self.ensure_keys()
        lam_reconstructed = share_1 + share_2
        n_sq = pub.nsquare
        # L(u) = (u - 1) // n
        u = pow(ciphertext_int, lam_reconstructed, n_sq)
        l_u = (u - 1) // pub.n
        # mu = (L(g^lam mod n^2))^-1 mod n
        g_u = pow(pub.g, lam_reconstructed, n_sq)
        l_g = (g_u - 1) // pub.n
        mu = pow(l_g, -1, pub.n)
        return int((l_u * mu) % pub.n)
