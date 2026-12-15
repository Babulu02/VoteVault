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
  const deployTxHash = deployTx ? deployTx.hash : null;
  console.log("EVoting deployed to:", address);
  if (deployTxHash) console.log("Deploy tx hash:", deployTxHash);

  let authoritySigner = deployer.address;
  const rawSignerKey = (process.env.AUTHORITY_SIGNER_KEY || "").trim();
  if (rawSignerKey) {
    const normSignerKey = rawSignerKey.startsWith("0x") ? rawSignerKey : `0x${rawSignerKey}`;
    const signerWallet = new hre.ethers.Wallet(normSignerKey);
    if (signerWallet.address.toLowerCase() !== deployer.address.toLowerCase()) {
      console.log("Setting authoritySigner to:", signerWallet.address);
      const tx = await contract.setAuthoritySigner(signerWallet.address);
      await tx.wait();
      authoritySigner = signerWallet.address;
    }
  }

  const outDir = path.join(__dirname, "..", "deployments");
  fs.mkdirSync(outDir, { recursive: true });
  const deploymentInfo = {
    address,
    contractAddress: address,
    deploymentId: crypto.randomUUID(),
    chainId,
    deployedBlock,
    deployTxHash,
    txHash: deployTxHash,
    abiVersion: "2.0.0",
    network: hre.network.name,
    deployer: deployer.address,
    electoralAuthority: deployer.address,
    authoritySigner,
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
