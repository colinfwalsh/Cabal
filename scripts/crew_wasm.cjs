// A fresh freestanding instance for each test, with no imports or shared memory.
const assert = require('node:assert/strict')
const [file, test] = process.argv.slice(2)
const moduleBytes = require('node:fs').readFileSync(file)
const wasm = new WebAssembly.Instance(new WebAssembly.Module(moduleBytes), {}).exports
assert(wasm.memory.buffer instanceof ArrayBuffer)
wasm.__wasm_call_ctors?.()
if (test === 'main') assert.equal(wasm.main(), 0)
else assert.throws(() => wasm.main(), WebAssembly.RuntimeError)
console.log('ok', test)
