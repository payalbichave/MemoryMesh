import { cpSync, existsSync, realpathSync } from 'node:fs'
import { resolve, sep } from 'node:path'

// Some Windows App Control policies block Rollup's native .node binding.
// Rollup publishes a Node-compatible WASM build with the same package API.
const root = realpathSync(resolve('node_modules'))
const source = realpathSync(resolve(root, '@rollup/wasm-node'))
const destination = resolve(root, 'rollup')
if (!source.startsWith(root + sep) || !destination.startsWith(root + sep) || !existsSync(source)) {
  throw new Error('Rollup WASM package path is outside node_modules or missing')
}
cpSync(source, destination, { recursive: true, force: true })

