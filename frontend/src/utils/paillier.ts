import { keccak256, toUtf8Bytes } from "ethers";

function modPow(base: bigint, exp: bigint, mod: bigint): bigint {
  let result = 1n;
  let b = ((base % mod) + mod) % mod;
  let e = exp;
  while (e > 0n) {
    if (e & 1n) {
      result = (result * b) % mod;
    }
    e >>= 1n;
    b = (b * b) % mod;
  }
  return result;
}

function gcd(a: bigint, b: bigint): bigint {
  let x = a;
  let y = b;
  while (y !== 0n) {
    const t = x % y;
    x = y;
    y = t;
  }
  return x;
}

function randomBigIntBelow(limit: bigint): bigint {
  const bitLen = limit.toString(2).length;
  const byteLen = Math.ceil(bitLen / 8);
  const bytes = new Uint8Array(byteLen);
  for (;;) {
    crypto.getRandomValues(bytes);
    let val = 0n;
    for (let i = 0; i < byteLen; i++) {
      val = (val << 8n) + BigInt(bytes[i]);
    }
    val = val % limit;
    if (val > 1n) return val;
  }
}

function randomCoprime(n: bigint): bigint {
  for (;;) {
    const r = randomBigIntBelow(n);
    if (gcd(r, n) === 1n) return r;
  }
}

/**
 * Encrypts a one-hot ballot vector in the browser using Paillier (g = n + 1).
 * The plaintext candidateIndex never leaves the browser.
 */
export function encryptBallotInBrowser(
  candidateIndex: number,
  numCandidates: number,
  nDecimal: string
): { ciphertexts: string[]; ciphertextHash: string } {
  if (candidateIndex < 0 || candidateIndex >= numCandidates) {
    throw new Error("Invalid candidate selection");
  }
  const n = BigInt(nDecimal);
  const n2 = n * n;
  const ciphertexts: string[] = [];

  for (let i = 0; i < numCandidates; i++) {
    const m = i === candidateIndex ? 1n : 0n;
    const r = randomCoprime(n);
    const gm = (1n + m * n) % n2;
    const rn = modPow(r, n, n2);
    const c = (gm * rn) % n2;
    ciphertexts.push(c.toString());
  }

  const ciphertextHash = keccak256(toUtf8Bytes(JSON.stringify(ciphertexts)));
  return { ciphertexts, ciphertextHash };
}
