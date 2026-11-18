/** Verify actual Canvas UI deep-link selection without installing the app. */
import assert from 'node:assert/strict'
import { readFileSync, readdirSync, mkdirSync, writeFileSync } from 'node:fs'
import { resolve } from 'node:path'
import { build } from 'esbuild'
import { chromium } from 'playwright'

const root = resolve(import.meta.dirname, '..')
const cache = resolve(process.env.HOME,'Library/Caches/ms-playwright')
const revision = readdirSync(cache).filter(n=>/^chromium-\d+$/.test(n)).sort((a,b)=>Number(b.split('-')[1])-Number(a.split('-')[1]))[0]
const executablePath=process.env.CANVAS_BROWSER || resolve(cache,revision,'chrome-mac-arm64/Google Chrome for Testing.app/Contents/MacOS/Google Chrome for Testing')
const compiled=await build({
  stdin:{contents:'import React from "react"; import {createRoot} from "react-dom/client"; import App from "./ui/index.mjs"; createRoot(document.getElementById("app")).render(React.createElement(App));',resolveDir:root},
  bundle:true,write:false,format:'iife',platform:'browser',define:{'process.env.NODE_ENV':'"production"'},
  plugins:[{name:'isolated-sdk',setup(b){
    b.onResolve({filter:/^@kirocrew\/app-sdk$/},()=>({path:'sdk',namespace:'stub'}))
    b.onLoad({filter:/.*/,namespace:'stub'},()=>({contents:'export function useChatLauncher(){return {openChat(){throw new Error("chat unavailable in isolated preview")}}}'}))
  }}],
})
const source=readFileSync(resolve(root,'tests/generic.canvas.tsx'),'utf8')
const wanted='account~personal-agi-history-history1-revision1.canvas.tsx'
const next='account~personal-agi-history-history1-revision2.canvas.tsx'
const foreign='account~personal-agi-history-foreign-revision1.canvas.tsx'
const browser=await chromium.launch({executablePath,headless:true})
const results=[]
try {
  const context=await browser.newContext({acceptDownloads:true})
  const reads=[]
  await context.route('**/*',async route=>{
    const url=new URL(route.request().url())
    if(url.pathname==='/bundle.js') return route.fulfill({body:compiled.outputFiles[0].text,contentType:'text/javascript'})
    if(url.pathname==='/api/apps/canvas/config') return route.fulfill({json:{canvasDir:'/isolated/never-written'}})
    if(url.pathname==='/api/apps/canvas/canvases') return route.fulfill({json:{canvases:[
      {name:'legacy.canvas.tsx',stem:'legacy',sources:[]},
      {name:wanted,stem:'owned-revision1',immutable:true,refreshable:false,sources:[]},
      {name:next,stem:'owned-revision2',immutable:true,refreshable:false,sources:[]},
    ]}})
    if(url.pathname.startsWith('/api/apps/canvas/canvas/')) {
      const name=decodeURIComponent(url.pathname.split('/').pop())
      reads.push(name)
      return route.fulfill(name===foreign ? {status:404,json:{error:'not found'}} : {json:{name,source,data:{},meta:{},immutable:name.startsWith('account~')}})
    }
    if(url.hostname==='canvas-preview.test') return route.fulfill({body:'<!doctype html><html><body><div id="app"></div><script src="/bundle.js"></script></body></html>',contentType:'text/html'})
    return route.abort() // Loader dependencies are exercised in preview-export.mjs.
  })
  const page=await context.newPage()
  await page.goto('http://canvas-preview.test/apps/canvas?canvas='+encodeURIComponent(wanted))
  await page.getByRole('button',{name:'Export HTML',exact:true}).waitFor()
  assert.ok(reads.includes(wanted))
  assert.ok(!reads.includes('legacy.canvas.tsx'))
  assert.equal(await page.getByRole('button',{name:'Discuss & change'}).isDisabled(),true)
  // Same-app SDK navigation may retain the mounted AppHost. Poll only the local
  // URL to handle this case, never poll a report endpoint to detect navigation.
  await page.evaluate(name=>history.pushState({},'', '?canvas='+encodeURIComponent(name)),next)
  await page.waitForFunction(name=>document.querySelector('iframe')?.srcdoc.includes('Generic export fixture'),next)
  await page.waitForTimeout(700)
  assert.ok(reads.includes(next))
  await page.evaluate(name=>history.pushState({},'', '?canvas='+encodeURIComponent(name)),foreign)
  await page.getByText('Requested canvas is unavailable to this account.',{exact:true}).waitFor()
  assert.equal(await page.getByRole('button',{name:'Export HTML',exact:true}).count(),0)
  assert.ok(!reads.includes('legacy.canvas.tsx'))
  mkdirSync(resolve(root,'test-results'),{recursive:true})
  await page.screenshot({path:resolve(root,'test-results/managed-navigation-denied.png')})
  results.push({case:'owned exact deep link, same-app revision change, foreign 404',result:'passed',readHandles:reads})
  await context.close()
  writeFileSync(resolve(root,'test-results/managed-navigation-proof.json'),JSON.stringify(results,null,2)+'\n')
  console.log(JSON.stringify(results,null,2))
} finally {await browser.close()}
