const { expect } = require("chai");
const { ethers } = require("hardhat");

const VOUCHER_TYPES = {
  VoteVoucher: [
    { name: "voterCommitment", type: "bytes32" },
    { name: "electionId", type: "uint256" },
    { name: "positionId", type: "uint256" },
    { name: "wallet", type: "address" },
    { name: "ciphertextHash", type: "bytes32" },
    { name: "nonce", type: "bytes32" },
    { name: "expiry", type: "uint256" },
  ],
};

async function signVoucher(contract, signer, voucher) {
  const network = await ethers.provider.getNetwork();
  const domain = {
    name: "VoteVault",
    version: "1",
    chainId: network.chainId,
    verifyingContract: await contract.getAddress(),
  };
  return signer.signTypedData(domain, VOUCHER_TYPES, voucher);
}

describe("EVoting Smart Contract (Timer + Wallet-Bound EIP-712 Voucher)", function () {
  async function deployFixture() {
    const [ea, voter1, voter2, attacker, authoritySigner] = await ethers.getSigners();
    const EVoting = await ethers.getContractFactory("EVoting");
    const contract = await EVoting.deploy();
    await contract.waitForDeployment();
    await contract.connect(ea).setAuthoritySigner(authoritySigner.address);
    return { contract, ea, voter1, voter2, attacker, authoritySigner };
  }

  async function setupOpenElection(contract, ea, durationSeconds = 300) {
    await contract.connect(ea).createElection("General Election 2026");
    await contract.connect(ea).addPosition(1, "President");
    await contract.connect(ea).addCandidate(1, 1, "Alice");
    await contract.connect(ea).addCandidate(1, 1, "Bob");

    const commitment1 = ethers.keccak256(ethers.toUtf8Bytes("voter-commitment-1"));
    const commitment2 = ethers.keccak256(ethers.toUtf8Bytes("voter-commitment-2"));
    await contract.connect(ea).registerVotersBatch(1, [commitment1, commitment2]);
    await contract.connect(ea).openVoting(1, durationSeconds);

    return { commitment1, commitment2 };
  }

  async function futureExpiry(seconds = 120) {
    const latest = await ethers.provider.getBlock("latest");
    return BigInt(latest.timestamp + seconds);
  }

  it("executes full end-to-end lifecycle with timer, vouchers, evm_increaseTime, and publishResult", async function () {
    const { contract, ea, voter1, voter2, authoritySigner } = await deployFixture();
    const { commitment1, commitment2 } = await setupOpenElection(contract, ea, 300);

    const electionBefore = await contract.elections(1);
    expect(electionBefore.endTime).to.be.greaterThan(electionBefore.startTime);
    const genesisHash = electionBefore.lastRecordHash;
    const expiry = await futureExpiry(120);

    const ctHash1 = ethers.keccak256(ethers.toUtf8Bytes("paillier-ct-1"));
    const voucher1 = {
      voterCommitment: commitment1,
      electionId: 1n,
      positionId: 1n,
      wallet: voter1.address,
      ciphertextHash: ctHash1,
      nonce: ethers.keccak256(ethers.toUtf8Bytes("voucher-nonce-1")),
      expiry,
    };
    const sig1 = await signVoucher(contract, authoritySigner, voucher1);
    const tx1 = await contract.connect(voter1).castVote(ctHash1, "ipfs://ballot-1", voucher1, sig1);
    const receipt1 = await tx1.wait();

    const event1 = receipt1.logs
      .map((l) => contract.interface.parseLog(l))
      .find((e) => e && e.name === "VoteCast");
    expect(event1).to.not.be.undefined;
    expect(event1.args.recordHash).to.not.equal(genesisHash);

    const verified1 = await contract.verifyReceipt(1, event1.args.receiptCode);
    expect(verified1.exists).to.equal(true);
    expect(verified1.positionId).to.equal(1n);
    expect(verified1.ciphertextHash).to.equal(ctHash1);

    const ctHash2 = ethers.keccak256(ethers.toUtf8Bytes("paillier-ct-2"));
    const voucher2 = {
      voterCommitment: commitment2,
      electionId: 1n,
      positionId: 1n,
      wallet: voter2.address,
      ciphertextHash: ctHash2,
      nonce: ethers.keccak256(ethers.toUtf8Bytes("voucher-nonce-2")),
      expiry,
    };
    const sig2 = await signVoucher(contract, authoritySigner, voucher2);
    await contract.connect(voter2).castVote(ctHash2, "ipfs://ballot-2", voucher2, sig2);

    // Advance chain time past endTime
    await ethers.provider.send("evm_increaseTime", [305]);
    await ethers.provider.send("evm_mine", []);

    const tallyHash = ethers.keccak256(ethers.toUtf8Bytes("final-tally-2-0"));
    await expect(contract.connect(authoritySigner).publishResult(1, tallyHash, 0, false))
      .to.emit(contract, "ResultPublished")
      .withArgs(1, tallyHash, 0, false);

    const el = await contract.elections(1);
    expect(el.resultPublished).to.equal(true);
    expect(el.tallyHash).to.equal(tallyHash);
    expect(el.winnerId).to.equal(0n);
    expect(el.isTie).to.equal(false);
  });

  it("rejects voting with no voucher (empty signature)", async function () {
    const { contract, ea, voter1 } = await deployFixture();
    const { commitment1 } = await setupOpenElection(contract, ea);
    const ctHash = ethers.keccak256(ethers.toUtf8Bytes("ct-no-sig"));
    const voucher = {
      voterCommitment: commitment1,
      electionId: 1n,
      positionId: 1n,
      wallet: voter1.address,
      ciphertextHash: ctHash,
      nonce: ethers.keccak256(ethers.toUtf8Bytes("no-sig-nonce")),
      expiry: await futureExpiry(120),
    };
    await expect(
      contract.connect(voter1).castVote(ctHash, "ipfs://no-sig", voucher, "0x")
    ).to.be.revertedWithCustomError(contract, "InvalidSignature");
  });

  it("rejects admin wallet voting (with or without voucher)", async function () {
    const { contract, ea, authoritySigner } = await deployFixture();
    const { commitment1 } = await setupOpenElection(contract, ea);
    const ctHash = ethers.keccak256(ethers.toUtf8Bytes("ct-admin"));
    const voucher = {
      voterCommitment: commitment1,
      electionId: 1n,
      positionId: 1n,
      wallet: ea.address,
      ciphertextHash: ctHash,
      nonce: ethers.keccak256(ethers.toUtf8Bytes("admin-vote-nonce")),
      expiry: await futureExpiry(120),
    };
    const sig = await signVoucher(contract, authoritySigner, voucher);
    await expect(
      contract.connect(ea).castVote(ctHash, "ipfs://admin", voucher, sig)
    ).to.be.revertedWithCustomError(contract, "NotAuthorized");
  });

  it("rejects expired vouchers with VoucherExpired", async function () {
    const { contract, ea, voter1, authoritySigner } = await deployFixture();
    const { commitment1 } = await setupOpenElection(contract, ea);
    const latest = await ethers.provider.getBlock("latest");
    const ctHash = ethers.keccak256(ethers.toUtf8Bytes("ct-expired"));
    const expiredVoucher = {
      voterCommitment: commitment1,
      electionId: 1n,
      positionId: 1n,
      wallet: voter1.address,
      ciphertextHash: ctHash,
      nonce: ethers.keccak256(ethers.toUtf8Bytes("expired-nonce")),
      expiry: BigInt(latest.timestamp - 10),
    };
    const sig = await signVoucher(contract, authoritySigner, expiredVoucher);

    await expect(
      contract.connect(voter1).castVote(ctHash, "ipfs://expired", expiredVoucher, sig)
    ).to.be.revertedWithCustomError(contract, "VoucherExpired");
  });

  it("rejects reused voucher and double voting with AlreadyVoted", async function () {
    const { contract, ea, voter1, authoritySigner } = await deployFixture();
    const { commitment1 } = await setupOpenElection(contract, ea);
    const expiry = await futureExpiry(120);
    const ctHash = ethers.keccak256(ethers.toUtf8Bytes("ct-reuse"));

    const voucher1 = {
      voterCommitment: commitment1,
      electionId: 1n,
      positionId: 1n,
      wallet: voter1.address,
      ciphertextHash: ctHash,
      nonce: ethers.keccak256(ethers.toUtf8Bytes("reuse-nonce-1")),
      expiry,
    };
    const sig1 = await signVoucher(contract, authoritySigner, voucher1);
    await contract.connect(voter1).castVote(ctHash, "ipfs://ballot-1", voucher1, sig1);

    await expect(
      contract.connect(voter1).castVote(ctHash, "ipfs://ballot-1-replay", voucher1, sig1)
    ).to.be.revertedWithCustomError(contract, "AlreadyVoted");

    const voucher2 = {
      voterCommitment: commitment1,
      electionId: 1n,
      positionId: 1n,
      wallet: voter1.address,
      ciphertextHash: ctHash,
      nonce: ethers.keccak256(ethers.toUtf8Bytes("reuse-nonce-2")),
      expiry,
    };
    const sig2 = await signVoucher(contract, authoritySigner, voucher2);
    await expect(
      contract.connect(voter1).castVote(ctHash, "ipfs://ballot-2", voucher2, sig2)
    ).to.be.revertedWithCustomError(contract, "AlreadyVoted");
  });

  it("rejects wrong sender with WrongSender and attacker signature with InvalidSignature", async function () {
    const { contract, ea, voter1, attacker, authoritySigner } = await deployFixture();
    const { commitment1 } = await setupOpenElection(contract, ea);
    const expiry = await futureExpiry(120);
    const ctHash = ethers.keccak256(ethers.toUtf8Bytes("ct-wrong-sender"));

    const voucher = {
      voterCommitment: commitment1,
      electionId: 1n,
      positionId: 1n,
      wallet: voter1.address,
      ciphertextHash: ctHash,
      nonce: ethers.keccak256(ethers.toUtf8Bytes("wrong-sender-nonce")),
      expiry,
    };
    const sig = await signVoucher(contract, authoritySigner, voucher);

    // Submitted from attacker instead of voucher.wallet (voter1) -> WrongSender
    await expect(
      contract.connect(attacker).castVote(ctHash, "ipfs://wrong", voucher, sig)
    ).to.be.revertedWithCustomError(contract, "WrongSender");

    const forgedVoucher = { ...voucher, wallet: attacker.address, nonce: ethers.keccak256(ethers.toUtf8Bytes("forged")) };
    const forgedSig = await signVoucher(contract, attacker, forgedVoucher);
    await expect(
      contract.connect(attacker).castVote(ctHash, "ipfs://forged", forgedVoucher, forgedSig)
    ).to.be.revertedWithCustomError(contract, "InvalidSignature");
  });

  it("rejects voting after endTime using evm_increaseTime (ElectionClosed)", async function () {
    const { contract, ea, voter1, authoritySigner } = await deployFixture();
    const { commitment1 } = await setupOpenElection(contract, ea, 60);

    await ethers.provider.send("evm_increaseTime", [65]);
    await ethers.provider.send("evm_mine", []);

    const ctHash = ethers.keccak256(ethers.toUtf8Bytes("ct-late"));
    const voucher = {
      voterCommitment: commitment1,
      electionId: 1n,
      positionId: 1n,
      wallet: voter1.address,
      ciphertextHash: ctHash,
      nonce: ethers.keccak256(ethers.toUtf8Bytes("late-nonce")),
      expiry: await futureExpiry(120),
    };
    const sig = await signVoucher(contract, authoritySigner, voucher);

    await expect(
      contract.connect(voter1).castVote(ctHash, "ipfs://late", voucher, sig)
    ).to.be.revertedWithCustomError(contract, "ElectionClosed");
  });

  it("rejects early publishResult before endTime and double publishResult (ResultAlreadyPublished)", async function () {
    const { contract, ea, attacker, authoritySigner } = await deployFixture();
    await setupOpenElection(contract, ea, 120);
    const tallyHash = ethers.keccak256(ethers.toUtf8Bytes("tally-hash-1"));

    // Non-authoritySigner rejected
    await expect(
      contract.connect(attacker).publishResult(1, tallyHash, 0, false)
    ).to.be.revertedWithCustomError(contract, "NotAuthorized");

    // Early publish before endTime rejected
    await expect(
      contract.connect(authoritySigner).publishResult(1, tallyHash, 0, false)
    ).to.be.revertedWithCustomError(contract, "ElectionClosed");

    // Advance past endTime -> succeeds once, second call reverts ResultAlreadyPublished
    await ethers.provider.send("evm_increaseTime", [125]);
    await ethers.provider.send("evm_mine", []);

    await contract.connect(authoritySigner).publishResult(1, tallyHash, 0, false);
    await expect(
      contract.connect(authoritySigner).publishResult(1, tallyHash, 1, false)
    ).to.be.revertedWithCustomError(contract, "ResultAlreadyPublished");
  });

  it("records gas report for castVote and publishResult", async function () {
    const { contract, ea, voter1, authoritySigner } = await deployFixture();
    const { commitment1 } = await setupOpenElection(contract, ea, 120);
    const ctHash = ethers.keccak256(ethers.toUtf8Bytes("ct-gas"));
    const voucher = {
      voterCommitment: commitment1,
      electionId: 1n,
      positionId: 1n,
      wallet: voter1.address,
      ciphertextHash: ctHash,
      nonce: ethers.keccak256(ethers.toUtf8Bytes("gas-nonce")),
      expiry: await futureExpiry(120),
    };
    const sig = await signVoucher(contract, authoritySigner, voucher);

    const tx = await contract.connect(voter1).castVote(ctHash, "ipfs://gas-test", voucher, sig);
    const voteReceipt = await tx.wait();

    await ethers.provider.send("evm_increaseTime", [125]);
    await ethers.provider.send("evm_mine", []);
    const pubTx = await contract
      .connect(authoritySigner)
      .publishResult(1, ethers.keccak256(ethers.toUtf8Bytes("gas-tally")), 0, false);
    const pubReceipt = await pubTx.wait();

    console.log(`    [Gas] castVote: ${voteReceipt.gasUsed.toString()} | publishResult: ${pubReceipt.gasUsed.toString()}`);
    expect(voteReceipt.gasUsed).to.be.lessThan(300000n);
    expect(pubReceipt.gasUsed).to.be.lessThan(150000n);
  });

  it("rejects a voucher signed for a different contract address (InvalidSignature)", async function () {
    const { contract, ea, voter1, authoritySigner } = await deployFixture();
    const { commitment1 } = await setupOpenElection(contract, ea);
    const EVoting = await ethers.getContractFactory("EVoting");
    const otherContract = await EVoting.deploy();
    await otherContract.waitForDeployment();

    const ctHash = ethers.keccak256(ethers.toUtf8Bytes("ct-other-contract"));
    const voucher = {
      voterCommitment: commitment1,
      electionId: 1n,
      positionId: 1n,
      wallet: voter1.address,
      ciphertextHash: ctHash,
      nonce: ethers.keccak256(ethers.toUtf8Bytes("other-contract-nonce")),
      expiry: await futureExpiry(120),
    };
    const sigForOtherContract = await signVoucher(otherContract, authoritySigner, voucher);

    await expect(
      contract.connect(voter1).castVote(ctHash, "ipfs://wrong-domain", voucher, sigForOtherContract)
    ).to.be.revertedWithCustomError(contract, "InvalidSignature");
  });
});
