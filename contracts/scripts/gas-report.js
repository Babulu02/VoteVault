const hre = require("hardhat");

async function measureGas(label, txPromise) {
  const tx = await txPromise;
  const receipt = await tx.wait();
  return {
    operation: label,
    gasUsed: receipt.gasUsed.toString(),
  };
}

async function main() {
  const [ea, voter1, voter2] = await hre.ethers.getSigners();
  const results = [];

  const EVoting = await hre.ethers.getContractFactory("EVoting");
  const contract = await EVoting.deploy();
  const deployReceipt = await contract.deploymentTransaction().wait();
  results.push({
    operation: "deploy(EVoting)",
    gasUsed: deployReceipt.gasUsed.toString(),
  });

  results.push(await measureGas("createElection", contract.connect(ea).createElection("University Senate 2026")));
  results.push(await measureGas("addPosition", contract.connect(ea).addPosition(1, "President")));
  results.push(await measureGas("addCandidate(1)", contract.connect(ea).addCandidate(1, 1, "Candidate A")));
  results.push(await measureGas("addCandidate(2)", contract.connect(ea).addCandidate(1, 1, "Candidate B")));

  const c1 = hre.ethers.keccak256(hre.ethers.toUtf8Bytes("voter-id-001"));
  const c2 = hre.ethers.keccak256(hre.ethers.toUtf8Bytes("voter-id-002"));
  results.push(await measureGas("registerVoter(single)", contract.connect(ea).registerVoter(1, c1)));
  results.push(await measureGas("registerVotersBatch(1)", contract.connect(ea).registerVotersBatch(1, [c2])));

  results.push(await measureGas("openVoting", contract.connect(ea).openVoting(1)));

  const n1 = hre.ethers.keccak256(hre.ethers.toUtf8Bytes("nullifier-001-pos1"));
  const ct1 = hre.ethers.keccak256(hre.ethers.toUtf8Bytes("paillier-ciphertext-001"));
  results.push(
    await measureGas(
      "castVote",
      contract.connect(voter1).castVote(1, 1, c1, n1, ct1, "ipfs://QmExampleBallot001")
    )
  );

  const n2 = hre.ethers.keccak256(hre.ethers.toUtf8Bytes("nullifier-002-pos1"));
  const ct2 = hre.ethers.keccak256(hre.ethers.toUtf8Bytes("paillier-ciphertext-002"));
  results.push(
    await measureGas(
      "castVote(2nd)",
      contract.connect(voter2).castVote(1, 1, c2, n2, ct2, "ipfs://QmExampleBallot002")
    )
  );

  results.push(await measureGas("closeVoting", contract.connect(ea).closeVoting(1)));

  const tallyHash = hre.ethers.keccak256(hre.ethers.toUtf8Bytes("tally:[1,1]"));
  results.push(await measureGas("publishTally", contract.connect(ea).publishTally(1, 1, tallyHash, [1, 1])));

  console.log("\n=== EVoting Gas Report (Hardhat Local EVM) ===");
  console.table(results);
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
