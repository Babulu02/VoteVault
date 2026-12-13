import { spawn } from "node:child_process";
import http from "node:http";
import path from "node:path";
import { fileURLToPath } from "node:url";

const __dirname = path.dirname(fileURLToPath(import.meta.url));
const rootDir = path.resolve(__dirname, "..");
const contractsDir = path.join(rootDir, "contracts");
const backendDir = path.join(rootDir, "backend");
const frontendDir = path.join(rootDir, "frontend");
const isWin = process.platform === "win32";
const npmCmd = isWin ? "npm.cmd" : "npm";
const pyCmd = isWin
  ? path.join(rootDir, ".venv", "Scripts", "python.exe")
  : path.join(rootDir, ".venv", "bin", "python");

function waitForRpc(url, timeoutMs = 30000) {
  const start = Date.now();
  return new Promise((resolve, reject) => {
    const probe = () => {
      const req = http.request(
        url,
        { method: "POST", headers: { "Content-Type": "application/json" } },
        (res) => {
          res.resume();
          if (res.statusCode === 200) return resolve();
          retry();
        }
      );
      req.on("error", retry);
      req.write(JSON.stringify({ jsonrpc: "2.0", id: 1, method: "eth_chainId", params: [] }));
      req.end();
    };
    const retry = () => {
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
  console.log("[dev:all] Starting Hardhat node...");
  const children = [];
  const nodeProc = spawn(npmCmd, ["run", "node"], { cwd: contractsDir, stdio: "inherit", shell: isWin });
  children.push(nodeProc);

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

  await waitForRpc("http://127.0.0.1:8545");
  console.log("[dev:all] Hardhat RPC ready. Deploying EVoting contract...");
  await runOnce(npmCmd, ["run", "deploy"], contractsDir);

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
