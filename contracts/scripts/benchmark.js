const { ethers } = require("hardhat");

async function gasOf(label, txPromise) {
  const tx = await txPromise;
  const rc = await tx.wait();
  return { operation: label, gasUsed: Number(rc.gasUsed) };
}

async function benchmarkLoad(nVotes) {
  const [ea, voter] = await ethers.getSigners();
  const EVoting = await ethers.getContractFactory("EVoting");
  const contract = await EVoting.deploy();
  await contract.waitForDeployment();

  await (await contract.connect(ea).createElection(`Load_${nVotes}`)).wait();
  await (await contract.connect(ea).addPosition(1, "President")).wait();
  await (await contract.connect(ea).addCandidate(1, 1, "Alice")).wait();
  await (await contract.connect(ea).addCandidate(1, 1, "Bob")).wait();

  const commitments = [];
  const nullifiers = [];
  const ctHashes = [];
  for (let i = 0; i < nVotes; i++) {
    commitments.push(ethers.keccak256(ethers.toUtf8Bytes(`c-${nVotes}-${i}`)));
    nullifiers.push(ethers.keccak256(ethers.toUtf8Bytes(`n-${nVotes}-${i}`)));
    ctHashes.push(ethers.keccak256(ethers.toUtf8Bytes(`ct-${nVotes}-${i}`)));
  }

  // Register in batches of 250
  for (let i = 0; i < nVotes; i += 250) {
    await (await contract.connect(ea).registerVotersBatch(1, commitments.slice(i, i + 250))).wait();
  }
  await (await contract.connect(ea).openVoting(1)).wait();

  const latenciesMs = [];
  const t0 = performance.now();
  for (let i = 0; i < nVotes; i++) {
    const s = performance.now();
    const tx = await contract
      .connect(voter)
      .castVote(1, 1, commitments[i], nullifiers[i], ctHashes[i], `offchain://b/${i}`);
    await tx.wait();
    latenciesMs.push(performance.now() - s);
  }
  const totalSec = (performance.now() - t0) / 1000.0;

  latenciesMs.sort((a, b) => a - b);
  const meanMs = latenciesMs.reduce((a, b) => a + b, 0) / latenciesMs.length;
  const p50Ms = latenciesMs[Math.floor(latenciesMs.length * 0.5)];
  const p95Ms = latenciesMs[Math.min(latenciesMs.length - 1, Math.floor(latenciesMs.length * 0.95))];

  return {
    votes: nVotes,
    totalSeconds: Number(totalSec.toFixed(4)),
    throughputTPS: Number((nVotes / totalSec).toFixed(2)),
    meanLatencyMs: Number(meanMs.toFixed(3)),
    p50LatencyMs: Number(p50Ms.toFixed(3)),
    p95LatencyMs: Number(p95Ms.toFixed(3)),
  };
}

async function main() {
  const [ea, voter1] = await ethers.getSigners();
  const EVoting = await ethers.getContractFactory("EVoting");
  const contract = await EVoting.deploy();
  const depRc = await contract.deploymentTransaction().wait();

  const gasTable = [
    { operation: "deploy", gasUsed: Number(depRc.gasUsed) },
    await gasOf("createElection", contract.connect(ea).createElection("Gas Bench")),
    await gasOf("addPosition", contract.connect(ea).addPosition(1, "President")),
    await gasOf("addCandidate", contract.connect(ea).addCandidate(1, 1, "Alice")),
    await gasOf("addCandidate_2", contract.connect(ea).addCandidate(1, 1, "Bob")),
  ];

  const c1 = ethers.keccak256(ethers.toUtf8Bytes("gas-c1"));
  const n1 = ethers.keccak256(ethers.toUtf8Bytes("gas-n1"));
  const ct1 = ethers.keccak256(ethers.toUtf8Bytes("gas-ct1"));
  gasTable.push(await gasOf("registerVoter", contract.connect(ea).registerVoter(1, c1)));
  gasTable.push(await gasOf("openVoting", contract.connect(ea).openVoting(1)));
  gasTable.push(
    await gasOf("castVote", contract.connect(voter1).castVote(1, 1, c1, n1, ct1, "offchain://b/1"))
  );
  gasTable.push(await gasOf("closeVoting", contract.connect(ea).closeVoting(1)));
  const th = ethers.keccak256(ethers.toUtf8Bytes("tally"));
  gasTable.push(await gasOf("publishTally", contract.connect(ea).publishTally(1, 1, th, [1, 0])));

  const loadSizes = [10, 100, 1000, 5000];
  const loadResults = [];
  for (const n of loadSizes) {
    loadResults.push(await benchmarkLoad(n));
  }

  console.log(JSON.stringify({ gasTable, loadResults }));
}

main().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
