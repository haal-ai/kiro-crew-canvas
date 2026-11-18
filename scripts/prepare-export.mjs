// Prepare runtime dependencies under an app-owned directory. Crew's package
// safe-copy intentionally drops every node_modules directory at install time.
import { cpSync, mkdirSync } from 'node:fs'
import { resolve } from 'node:path'
import { fileURLToPath } from 'node:url'
const root = resolve(fileURLToPath(new URL('..', import.meta.url)))
const platform = '@esbuild/' + process.platform + '-' + process.arch
for (const name of ['react', 'react-dom', 'scheduler', 'esbuild', platform]) {
  const dest = resolve(root, 'export-runtime', name)
  mkdirSync(dest, {recursive:true})
  cpSync(resolve(root, 'node_modules', name), dest, {recursive:true})
}
console.log('canvas: platform-local export runtime prepared')
