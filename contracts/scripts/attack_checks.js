const { ethers } = require("hardhat");

async function main() {
  const [ea, voter1, attacker] = await ethers.getSigners();
  const EVoting = await ethers.getContractFactory("EVoting");
  const contract = await EVoting.deploy();
  await contract.waitForDeployment();

  await (await contract.connect(ea).createElection("Attack Test Election")).wait();
  await (await contract.connect(ea).addPosition(1, "President")).wait();
  await (await contract.connect(ea).addCandidate(1, 1, "Alice")).wait();
  const c1 = ethers.keccak256(ethers.toUtf8Bytes("atk-voter-1"));
  await (await contract.connect(ea).registerVoter(1, c1)).wait();
  await (await contract.connect(ea).openVoting(1)).wait();

  const n1 = ethers.keccak256(ethers.toUtf8Bytes("atk-nullifier-1"));
  const ct1 = ethers.keccak256(ethers.toUtf8Bytes("atk-ct-1"));
  await (await contract.connect(voter1).castVote(1, 1, c1, n1, ct1, "ipfs://b1")).wait();

  let doubleVoteBlocked = false;
  let doubleVoteMsg = "";
  try {
    await (await contract.connect(voter1).castVote(1, 1, c1, n1, ct1, "ipfs://b1-dup")).wait();
    doubleVoteMsg = "Second castVote succeeded unexpectedly";
  } catch (err) {
    doubleVoteBlocked = true;
    doubleVoteMsg = err.message.split("\n")[0];
  }

  let unauthAdminBlocked = false;
  let unauthAdminMsg = "";
  try {
    await (await contract.connect(attacker).closeVoting(1)).wait();
    unauthAdminMsg = "Attacker closeVoting succeeded unexpectedly";
  } catch (err) {
    unauthAdminBlocked = true;
    unauthAdminMsg = err.message.split("\n")[0];
  }

  console.log(
    JSON.stringify({
      doubleVoteBlocked,
      doubleVoteMsg,
      unauthAdminBlocked,
      unauthAdminMsg,
    })
  );
}

main().catch((err) => {
  console.error(err);
  process.exitCode = 1;
});
