const hre = require("hardhat");
const fs = require("fs");
const path = require("path");

async function main() {
  const networkName = hre.network.name;
  const depPath = path.join(__dirname, "..", "deployments", `${networkName}.json`);
  if (!fs.existsSync(depPath)) {
    throw new Error(`Deployment file not found: ${depPath}`);
  }
  const dep = JSON.parse(fs.readFileSync(depPath, "utf8"));
  const address = dep.address || dep.contractAddress;
  if (!address) {
    throw new Error(`No contract address found in ${depPath}`);
  }
  console.log(`Verifying EVoting at ${address} on ${networkName}...`);
  try {
    await hre.run("verify:verify", {
      address,
      constructorArguments: [],
    });
    console.log(`Verified: https://sepolia.etherscan.io/address/${address}#code`);
  } catch (err) {
    const msg = String(err?.message || err);
    if (msg.toLowerCase().includes("already verified")) {
      console.log(`Already verified: https://sepolia.etherscan.io/address/${address}#code`);
      return;
    }
    throw err;
  }
}

main().catch((error) => {
  console.error(error);
  process.exitCode = 1;
});
