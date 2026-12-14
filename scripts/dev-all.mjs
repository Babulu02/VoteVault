import { spawn } from "node:child_process";
import fs from "node:fs";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, "..");
const contractsDir = path.join(rootDir, "contracts");
const backendDir = path.join(rootDir, "backend");
const frontendDir = path.join(rootDir, "frontend");
const rpcUrl = "http://127.0.0.1:8545";
const isWin = process.platform === "win32";
const npmCmd = isWin ? "npm.cmd" : "npm";
const pyCmd = isWin
  ? path.join(rootDir, ".venv", "Scripts", "python.exe")
  : path.join(rootDir, ".venv", "bin", "python");

function rpcCall(url, method, params = [], timeoutMs = 1500) {
  return new Promise((resolve, reject) => {
    const req = http.request(
      url,
      { method: "POST", headers: { "Content-Type": "application/json" }, timeout: timeoutMs },
      (res) => {
        let body = "";
        res.on("data", (chunk) => {
          body += chunk;
        });
        res.on("end", () => {
          if (res.statusCode !== 200) return reject(new Error(`RPC HTTP ${res.statusCode}`));
          try {
            const parsed = JSON.parse(body);
            if (parsed.error) return reject(new Error(parsed.error.message || "RPC error"));
            resolve(parsed.result);
          } catch (err) {
            reject(err);
          }
        });
      }
    );
    req.on("timeout", () => {
      req.destroy(new Error("RPC timeout"));
    });
    req.on("error", reject);
    req.write(JSON.stringify({ jsonrpc: "2.0", id: 1, method, params }));
    req.end();
  });
}

async function isRpcRunning(url) {
  try {
    await rpcCall(url, "eth_chainId", [], 1200);
    return true;
  } catch {
    return false;
  }
}

async function hasLiveDeployment(url) {
  const depPath = path.join(contractsDir, "deployments", "localhost.json");
  if (!fs.existsSync(depPath)) return false;
  try {
    const dep = JSON.parse(fs.readFileSync(depPath, "utf-8"));
    const addr = dep.address || dep.contractAddress;
    if (!addr || !addr.startsWith("0x")) return false;
    const code = await rpcCall(url, "eth_getCode", [addr, "latest"], 1500);
    return typeof code === "string" && code !== "0x" && code.length > 2;
  } catch {
    return false;
  }
}

function waitForRpc(url, timeoutMs = 30000) {
  const start = Date.now();
  return new Promise((resolve, reject) => {
    const probe = async () => {
      if (await isRpcRunning(url)) return resolve();
      if (Date.now() - start > timeoutMs) {
        return reject(new Error("Timed out waiting for Hardhat RPC"));
      }
      setTimeout(probe, 500);
    };
    probe();
  });
}

function runOnce(cmd, args, cwd) {
  return new Promise((resolve, reject) => {
    const child = spawn(cmd, args, { cwd, stdio: "inherit", shell: isWin });
    child.on("exit", (code) => {
      if (code === 0) resolve();
      else reject(new Error(`${cmd} ${args.join(" ")} exited with ${code}`));
    });
  });
}

async function main() {
  const children = [];
  const cleanup = () => {
    for (const c of children) {
      try {
        c.kill();
      } catch {
        // ignore
      }
    }
    process.exit(0);
  };
  process.on("SIGINT", cleanup);
  process.on("SIGTERM", cleanup);

  const alreadyRunning = await isRpcRunning(rpcUrl);
  if (alreadyRunning) {
    console.log(`[dev:all] Hardhat node already running on ${rpcUrl} - reusing existing chain (not restarting).`);
    const live = await hasLiveDeployment(rpcUrl);
    if (!live) {
      console.log("[dev:all] No active EVoting contract at saved address; deploying EVoting...");
      await runOnce(npmCmd, ["run", "deploy"], contractsDir);
    } else {
      console.log("[dev:all] Existing EVoting deployment detected on running node; keeping current contract.");
    }
  } else {
    console.log("[dev:all] Starting fresh Hardhat node...");
    const nodeProc = spawn(npmCmd, ["run", "node"], { cwd: contractsDir, stdio: "inherit", shell: isWin });
    children.push(nodeProc);

    await waitForRpc(rpcUrl);
    console.log("[dev:all] Hardhat RPC ready. Deploying EVoting contract...");
    await runOnce(npmCmd, ["run", "deploy"], contractsDir);
    console.warn(
      "\n[dev:all] WARNING: Chain reset: clear MetaMask activity data for each test account, and old elections no longer match this contract.\n"
    );
  }

  console.log("[dev:all] Starting FastAPI backend...");
  const apiProc = spawn(
    pyCmd,
    ["-m", "uvicorn", "app.main:app", "--host", "127.0.0.1", "--port", "8000", "--reload"],
    { cwd: backendDir, stdio: "inherit" }
  );
  children.push(apiProc);

  console.log("[dev:all] Starting Vite frontend...");
  const webProc = spawn(npmCmd, ["run", "dev"], { cwd: frontendDir, stdio: "inherit", shell: isWin });
  children.push(webProc);
}

main().catch((err) => {
  console.error("[dev:all] Failed:", err);
  process.exit(1);
});
