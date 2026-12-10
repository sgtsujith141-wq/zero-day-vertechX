// Export ABI + bytecode for the Python adapter: node scripts/export_artifact.js
const fs = require("fs");
const a = require("../artifacts/contracts/GhostLedger.sol/GhostLedger.json");
fs.writeFileSync(__dirname + "/../build/GhostLedger.json",
  JSON.stringify({ contractName: a.contractName, abi: a.abi, bytecode: a.bytecode, solc: "0.8.24" }, null, 2) + "\n");
console.log("wrote build/GhostLedger.json");
