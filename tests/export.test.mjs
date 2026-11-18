import { test } from 'node:test'
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, mkdirSync, cpSync, mkdtempSync } from 'node:fs'
import { resolve } from 'node:path'
import { tmpdir } from 'node:os'
import { execFileSync } from 'node:child_process'
import { exportHtml, loaderSurface } from '../scripts/export.mjs'

const fixture = readFileSync(new URL('./generic.canvas.tsx', import.meta.url), 'utf8')

test('exports the complete current shim and bundled dependencies', async () => {
  const { names } = loaderSurface()
  assert.equal(names.length, 19)
  const html = await exportHtml({source:fixture,name:'<report>',data:{count:4}})
  assert.match(html, /<title>&lt;report&gt;<\/title>/)
  assert.match(html, /sandbox="allow-scripts allow-popups allow-popups-to-escape-sandbox"/)
  assert.doesNotMatch(html, /<script[^>]+src=/)
  assert.doesNotMatch(html, /https:\/\/(esm\.sh|cdn\.jsdelivr)/)
  assert.doesNotMatch(html, /\/api\/apps|session_token|parent\.postMessage/)
  assert.match(html, /connect-src &#39;none&#39;/)
})

test('fails unsupported imports without executing source in Node', async () => {
  await assert.rejects(exportHtml({source:'import fs from "node:fs"; export default function C(){return fs.readFileSync("private")}'}), /cannot import/)
  await assert.rejects(exportHtml({source:'export default function C(){import("react");return null}'}), /cannot import/)
  await assert.rejects(exportHtml({source:fixture,theme:'custom'}), /theme must/)
})

test('accepts named aliases through esbuild and fails closed on loader drift', async () => {
  const html = await exportHtml({source:'import {Table as CrewTable} from "crew/canvas"; export default function C(){return <CrewTable rows={[]} columns={[]}/>}'})
  assert.match(html, /Standalone Canvas/)
  assert.throws(()=>loaderSurface('changed loader'), /surface changed/)
})

test('prepared app exports after node_modules is excluded from the package', () => {
  const root = resolve(import.meta.dirname, '..')
  execFileSync(process.execPath,[resolve(root,'scripts/prepare-export.mjs')])
  const isolated = mkdtempSync(resolve(tmpdir(),'canvas-package-test-'))
  for (const dir of ['scripts','ui','export-runtime']) cpSync(resolve(root,dir),resolve(isolated,dir),{recursive:true})
  const html = execFileSync(process.execPath,[resolve(isolated,'scripts/export.mjs')],{
    input:JSON.stringify({source:fixture}),encoding:'utf8',maxBuffer:4*1024*1024,
  })
  assert.match(html,/Standalone Canvas/)
})

// Explicit local artifacts for hands-on QA. No private lifecycle source is committed.
if (process.env.CANVAS_EXPORT_PROOF_DIR) {
  mkdirSync(process.env.CANVAS_EXPORT_PROOF_DIR, {recursive:true})
  writeFileSync(resolve(process.env.CANVAS_EXPORT_PROOF_DIR,'generic.html'), await exportHtml({source:fixture,data:{count:4},name:'generic'}))
}
