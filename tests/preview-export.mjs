/** Hands-on browser proof, including the installed loader in an isolated page.
 * Optional lifecycle source is read-only and never committed or installed.
 */
import assert from 'node:assert/strict'
import { readFileSync, writeFileSync, mkdirSync, readdirSync } from 'node:fs'
import { resolve } from 'node:path'
import { pathToFileURL } from 'node:url'
import vm from 'node:vm'
import { chromium } from 'playwright'
import { build } from 'esbuild'
import { exportHtml, loaderSurface } from '../scripts/export.mjs'

const root = resolve(import.meta.dirname, '..')
const proof = resolve(root, 'test-results')
mkdirSync(proof, { recursive:true })
const home = process.env.HOME
const cache = resolve(home, 'Library/Caches/ms-playwright')
const revision = readdirSync(cache).filter(n=>/^chromium-\d+$/.test(n)).sort((a,b)=>Number(b.split('-')[1])-Number(a.split('-')[1]))[0]
const executablePath = process.env.CANVAS_BROWSER || resolve(cache, revision, 'chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing')
const browser = await chromium.launch({executablePath,headless:true})
const results = []
const generic = readFileSync(resolve(root,'tests/generic.canvas.tsx'),'utf8')
const lifecyclePath = process.env.CANVAS_LIFECYCLE_SOURCE
const fixtures = [{name:'generic',source:generic}]
if (lifecyclePath) fixtures.push({name:'lifecycle',source:readFileSync(lifecyclePath,'utf8')})

async function exercise(page, name, standalone) {
  const frame = page.frameLocator('iframe')
  if (name === 'generic') {
    await frame.getByRole('heading',{name:'Generic export fixture'}).waitFor()
    assert.equal(await frame.getByRole('cell',{name:'Alpha',exact:true}).count(),1)
    await frame.getByRole('textbox',{name:'Search',exact:true}).fill('Beta')
    assert.equal(await frame.getByRole('cell',{name:'Alpha',exact:true}).count(),0)
    assert.equal(await frame.getByRole('cell',{name:'Beta',exact:true}).count(),1)
    await frame.getByRole('button',{name:'Evidence tab'}).click()
    await frame.getByText('Evidence detail',{exact:true}).click()
    assert.equal(await frame.getByText('Verified detail body').isVisible(),true)
    await frame.getByRole('button',{name:'Increment twice'}).click()
    // The standalone hook supports React functional updates; installed hook has
    // its historical stale-closure behavior, so don't assert that improvement there.
    if (standalone) assert.equal(await frame.getByLabel('Count',{exact:true}).textContent(),'6')
    if (standalone) {
      await frame.getByRole('button',{name:'Host action'}).click()
      await frame.getByRole('status').filter({hasText:'requires Kiro Crew'}).waitFor()
      assert.equal(await page.frames()[1].evaluate(()=>window.PWNED), undefined)
      assert.equal(await page.frames()[1].evaluate(()=>{try{return parent.document.title}catch{return 'blocked'}}),'blocked')
    }
  } else {
    await frame.getByRole('heading',{name:'Personal AGI — intent, construction history and issues'}).waitFor()
    await frame.getByRole('button',{name:'Issues',exact:true}).click()
    const details = frame.locator('details')
    assert.ok(await details.count() > 0)
    await details.first().locator('summary').click()
    assert.equal(await details.first().getAttribute('open'),'')
    await frame.getByRole('button',{name:'Current position',exact:true}).click()
    assert.ok(await frame.getByRole('table').count() > 0)
    await frame.getByRole('button',{name:'Evidence',exact:true}).click()
    assert.ok(await frame.locator('details').count() >= 20)
    await frame.getByRole('textbox').fill('K1')
    assert.ok(await frame.locator('details').count() < 20)
    await frame.getByRole('textbox').fill('')
  }
  if (standalone) {
    await frame.getByRole('combobox',{name:'Theme',exact:true}).selectOption('dark')
    assert.equal(await page.frames()[1].evaluate(()=>document.body.style.background),'rgb(18, 19, 26)')
    await frame.getByRole('combobox',{name:'Theme',exact:true}).selectOption('light')
    assert.equal(await page.frames()[1].evaluate(()=>document.body.style.background),'rgb(255, 255, 255)')
  }
}

try {
  for (const fixture of fixtures) {
    const output = resolve(proof,fixture.name+'.html')
    writeFileSync(output, await exportHtml({...fixture,data:{count:4}}))
    const context = await browser.newContext({offline:true,viewport:{width:1440,height:1000}})
    const page = await context.newPage()
    const errors=[], requests=[]
    page.on('pageerror',e=>errors.push(String(e)))
    page.on('request',r=>{if (/^https?:/.test(r.url())) requests.push(r.url())})
    await page.goto(pathToFileURL(output).href)
    await exercise(page,fixture.name,true)
    assert.deepEqual(errors,[])
    assert.deepEqual(requests,[])
    await page.screenshot({path:resolve(proof,fixture.name+'-standalone.png'),fullPage:true})
    results.push({name:fixture.name,mode:'offline-standalone',interactions:'passed',requests:requests.length,pageErrors:errors.length,bytes:readFileSync(output).length})
    await context.close()
  }

  const installedPath = process.env.CANVAS_INSTALLED_LOADER || resolve(home,'.kiro/crew/apps/canvas/ui/index.mjs')
  const loader = readFileSync(installedPath,'utf8')
  const frameFn = loader.slice(loader.indexOf('function buildFrameDoc('),loader.indexOf('\nfunction CanvasFrame('))
  assert.ok(frameFn.startsWith('function buildFrameDoc('))
  const {palette} = loaderSurface(loader)
  // Dependencies are fulfilled locally at their original pinned URLs: the
  // installed loader itself runs unchanged, without gateway or installation.
  const reactUrl='https://esm.sh/react@18.3.1/es2022/react.mjs'
  async function module(contents,externalReact=false){
    const out=await build({stdin:{contents,resolveDir:root},bundle:true,write:false,format:'esm',platform:'browser',define:{'process.env.NODE_ENV':'"production"'},
      banner:externalReact?{js:`import __SharedReact from '${reactUrl}'; const require = id => { if(id==='${reactUrl}') return __SharedReact; throw new Error('Unsupported fixture require: '+id) };`}:undefined,
      plugins:externalReact?[{name:'one-react',setup(b){b.onResolve({filter:/^react$/},()=>({path:reactUrl,external:true}))}}]:[]})
    return out.outputFiles[0].text
  }
  const clientUrl='https://esm.sh/react-dom@18.3.1/es2022/client.mjs'
  const jsxUrl='https://esm.sh/react@18.3.1/es2022/jsx-runtime.mjs'
  const modules = {
    [reactUrl]: await module('import React from "react"; export default React; export const {useState,useEffect,useRef,useMemo,useCallback,createContext,useContext,createElement,Fragment}=React;'),
    'https://esm.sh/react@18.3.1': `export {default} from '${reactUrl}'; export * from '${reactUrl}';`,
    [clientUrl]: await module('export {createRoot,hydrateRoot} from "react-dom/client"',true),
    'https://esm.sh/react-dom@18.3.1/client': `export * from '${clientUrl}';`,
    'https://esm.sh/react-dom@18.3.1/es2022/react-dom.mjs': await module('export * from "react-dom"; export {default} from "react-dom";',true),
    [jsxUrl]: await module('export {jsx,jsxs,Fragment} from "react/jsx-runtime"',true),
    'https://esm.sh/react@18.3.1/jsx-runtime': `export * from '${jsxUrl}';`,
    'https://cdn.jsdelivr.net/npm/esbuild-wasm@0.24.0/esm/browser.min.js': readFileSync(resolve(root,'node_modules/esbuild-wasm/esm/browser.min.js'),'utf8'),
  }
  for(const fixture of fixtures){
    const source = fixture.source.replace(/^    <p>\{'Literal.*$/m,'')
    const doc = vm.runInNewContext(`const BUILTIN=${palette}; ${frameFn}; buildFrameDoc(source,{count:4},BUILTIN.light)`,{source})
    const context=await browser.newContext({viewport:{width:1440,height:1000}})
    await context.route('**/*', async route=>{
      const url=route.request().url()
      if(modules[url]) return route.fulfill({body:modules[url],contentType:'text/javascript',headers:{'Access-Control-Allow-Origin':'*'}})
      if(url==='https://esm.sh/esbuild-wasm@0.24.0/esbuild.wasm') return route.fulfill({body:readFileSync(resolve(root,'node_modules/esbuild-wasm/esbuild.wasm')),contentType:'application/wasm',headers:{'Access-Control-Allow-Origin':'*'}})
      console.error('unmapped installed-loader dependency:',url)
      return route.abort()
    })
    const page=await context.newPage()
    page.setDefaultTimeout(10000)
    page.on('requestfailed',r=>console.error('installed dependency failed:',r.url(),r.failure()))
    page.on('pageerror',error=>console.error('installed preview page error:',String(error)))
    page.on('console',msg=>{if(msg.type()==='error') console.error('installed preview console:',msg.text())})
    await page.setContent('<iframe title="installed loader isolated preview" sandbox="allow-scripts" style="width:100%;height:950px;border:0"></iframe>')
    await page.locator('iframe').evaluate((frame,doc)=>{frame.srcdoc=doc},doc)
    try { await exercise(page,fixture.name,false) }
    catch(error){
      console.error('installed preview body:',await page.frames()[1].locator('body').innerText())
      throw error
    }
    await page.screenshot({path:resolve(proof,fixture.name+'-installed-loader.png'),fullPage:true})
    results.push({name:fixture.name,mode:'installed-loader-isolated-preview',interactions:'passed',dependencies:'local pinned URL fixtures; loader unchanged'})
    await context.close()
  }
  writeFileSync(resolve(proof,'render-proof.json'),JSON.stringify({installedLoader:installedPath,results},null,2)+'\n')
  console.log(JSON.stringify(results,null,2))
} finally {await browser.close()}
