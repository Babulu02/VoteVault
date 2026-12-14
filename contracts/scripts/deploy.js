const hre = require("hardhat");
const crypto = require("crypto");
const fs = require("fs");
const path = require("path");

async function main() {
  const [deployer] = await hre.ethers.getSigners();
  console.log("Deploying EVoting with Electoral Authority:", deployer.address);

  const EVoting = await hre.ethers.getContractFactory("EVoting");
  const contract = await EVoting.deploy();
  const deployTx = contract.deploymentTransaction();
  await contract.waitForDeployment();
  const receipt = deployTx ? await deployTx.wait() : null;

  const address = await contract.getAddress();
  const chainId = Number((await hre.ethers.provider.getNetwork()).chainId);
  const deployedBlock = receipt?.blockNumber ?? (await hre.ethers.provider.getBlockNumber());
  console.log("EVoting deployed to:", address);

  const outDir = path.join(__dirname, "..", "deployments");
  fs.mkdirSync(outDir, { recursive: true });
  const deploymentInfo = {
    address,
    contractAddress: address,
    deploymentId: crypto.randomUUID(),
    chainId,
    deployedBlock,
    abiVersion: "2.0.0",
    network: hre.network.name,
    electoralAuthority: deployer.address,
    deployedAt: new Date().toISOString(),
  };
  fs.writeFileSync(
    path.join(outDir, `${hre.network.name}.json`),
    JSON.stringify(deploymentInfo, null, 2)
  );
  console.log(`Saved deployment info to deployments/${hre.network.name}.json`);
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
