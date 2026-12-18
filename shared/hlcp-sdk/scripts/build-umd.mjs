import { readFileSync, writeFileSync, mkdirSync } from "node:fs";
import { dirname, resolve } from "node:path";
import { fileURLToPath } from "node:url";

const here = dirname(fileURLToPath(import.meta.url));
const root = resolve(here, "..");
const source = readFileSync(resolve(root, "src/index.js"), "utf8");

const transformed = source
  .replace(/^export const /gm, "const ")
  .replace(/^export function /gm, "function ")
  .replace(/^export default createHlcpClient;\s*$/m, "");

const bundle = `(function (root, factory) {
  if (typeof module === "object" && module.exports) {
    module.exports = factory();
  } else {
    root.Hlcp = factory();
  }
})(typeof globalThis !== "undefined" ? globalThis : this, function () {
  "use strict";
${transformed
  .split("\n")
  .map((line) => `  ${line}`)
  .join("\n")}
  return {
    HLCP_PROTOCOL,
    HLCP_SERVICE_KEYS,
    HLCP_SERVER_ONLY_EVENTS,
    createHlcpClient,
  };
});
`;

mkdirSync(resolve(root, "dist"), { recursive: true });
writeFileSync(resolve(root, "dist/hlcp-sdk.umd.js"), bundle, "utf8");
console.log("wrote dist/hlcp-sdk.umd.js");
