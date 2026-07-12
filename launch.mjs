import { spawn } from "node:child_process";
import { existsSync } from "node:fs";
import { dirname, join } from "node:path";
import { fileURLToPath } from "node:url";

const root = dirname(fileURLToPath(import.meta.url));
const python = process.platform === "win32"
  ? join(root, ".venv", "Scripts", "python.exe")
  : join(root, ".venv", "bin", "python");
const server = join(root, "src", "multi_agent_studio", "server.py");

if (!existsSync(python)) {
  const setup = process.platform === "win32" ? "setup.bat or setup.ps1" : "./setup.sh";
  process.stderr.write(`Virtual environment not found. Run ${setup} first.\n`);
  process.exit(1);
}

const child = spawn(python, [server], {
  cwd: root,
  env: process.env,
  stdio: "inherit",
  windowsHide: true,
});

child.on("error", (error) => {
  process.stderr.write(`Unable to start MCP server: ${error.message}\n`);
  process.exit(1);
});

child.on("exit", (code, signal) => {
  if (signal) process.kill(process.pid, signal);
  else process.exit(code ?? 1);
});
