/** Ghost Paper local chain. Compile: npx hardhat compile; node: npx hardhat node --port 8545 */
module.exports = {
  solidity: { version: "0.8.24", settings: { optimizer: { enabled: true, runs: 200 } } },
  networks: { hardhat: { chainId: 31337 } },
};
