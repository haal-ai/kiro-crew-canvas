/** Compile a stored canvas into one offline HTML file. No source is executed in Node. */
import { readFileSync, existsSync, realpathSync } from 'node:fs'
import { fileURLToPath, pathToFileURL } from 'node:url'
import { resolve, dirname } from 'node:path'

const appRoot = resolve(dirname(fileURLToPath(import.meta.url)), '..')
const vendor = resolve(appRoot, 'export-runtime')
const packaged = existsSync(resolve(vendor, 'esbuild/lib/main.js'))
if (packaged) {
  process.env.ESBUILD_BINARY_PATH = resolve(vendor, '@esbuild', process.platform + '-' + process.arch,
    process.platform === 'win32' ? 'esbuild.exe' : 'bin/esbuild')
}
const { build } = packaged
  ? await import(pathToFileURL(resolve(vendor, 'esbuild/lib/main.js')).href)
  : await import('esbuild')
const escapeHtml = (s) => String(s).replace(/[&<>"']/g, c => ({'&':'&amp;','<':'&lt;','>':'&gt;','"':'&quot;',"'":'&#39;'}[c]))
const scriptSafe = (s) => s.replace(/<\/script/gi, '<\\/script')

// Reuse the shipped loader's exact component bodies and palettes. Fail closed
// if a future loader changes the delimiters, rather than silently diverging.
export function loaderSurface(loader = readFileSync(resolve(appRoot, 'ui/index.mjs'), 'utf8')) {
  const palette = loader.match(/const BUILTIN = (\{[\s\S]*?\n\})\n/)
  const shim = loader.match(/  const h = React.createElement\n([\s\S]*?)\n\n  async function run\(\)/)
  if (!palette || !shim) throw new Error('Canvas loader surface changed; update the exporter adapter')
  const body = 'const h = React.createElement\n' + shim[1].replace('  const T = useHostTheme()\n', '')
  const names = [...body.matchAll(/^    (\w+):/gm)].map(m => m[1])
  if (!names.includes('Table') || !names.includes('Button')) throw new Error('Canvas component surface missing')
  return { palette: palette[1], body, names }
}

export async function exportHtml({ source, data = {}, name = 'canvas', theme = 'light' }, loader) {
  if (typeof source !== 'string' || !source.trim()) throw new Error('source required')
  if (!['dark', 'light'].includes(theme)) throw new Error('theme must be dark or light')
  const { palette, body, names } = loaderSurface(loader)
  const shim = `import React from 'react';
export const ThemeContext = React.createContext(null);
export function useHostTheme(){ return React.useContext(ThemeContext) }
const state = ${JSON.stringify(data && typeof data === 'object' && !Array.isArray(data) ? data : {})};
export function useCanvasState(key, def){
  const [v, setV] = React.useState(() => Object.hasOwn(state, key) ? state[key] : def);
  const set = React.useCallback(next => setV(prev => {
    const value = typeof next === 'function' ? next(prev) : next;
    state[key] = value; return value;
  }), [key]);
  return [v, set];
}
export function useCanvasAction(){ return () => {
  document.getElementById('export-status').textContent = 'This action requires Kiro Crew and is unavailable in this standalone snapshot.';
} }
function surface(T){ ${body}; return S }
${names.map(n => `export function ${n}(p){ return surface(useHostTheme()).${n}(p) }`).join('\n')}
`
  const entry = `import React from 'react';
import {createRoot} from 'react-dom/client';
import Canvas from 'canvas:source';
import {ThemeContext} from 'crew/canvas';
const palettes = ${palette};
class Boundary extends React.Component {
  constructor(p){ super(p); this.state={error:null} }
  static getDerivedStateFromError(error){return {error:String(error)}}
  render(){return this.state.error ? React.createElement('pre',{role:'alert'},this.state.error) : this.props.children}
}
function App(){
  const [mode,setMode]=React.useState(${JSON.stringify(theme)});
  const t=palettes[mode];
  document.body.style.background=t.bg.editor;
  document.body.style.color=t.text.primary;
  return React.createElement(ThemeContext.Provider,{value:t},
    React.createElement('header',{style:{display:'flex',gap:12,alignItems:'center',flexWrap:'wrap',marginBottom:16,borderBottom:'1px solid '+t.stroke.primary,paddingBottom:12}},
      React.createElement('span',null,'Standalone Canvas snapshot'),
      React.createElement('label',null,'Theme ',React.createElement('select',{'aria-label':'Theme',value:mode,onChange:e=>setMode(e.target.value)},
        React.createElement('option',{value:'light'},'Light'),React.createElement('option',{value:'dark'},'Dark'))),
      React.createElement('span',{id:'export-status',role:'status',style:{color:t.text.tertiary}},'Offline interactions · changes last until this page closes')),
    React.createElement(Boundary,null,React.createElement(Canvas)));
}
createRoot(document.getElementById('root')).render(React.createElement(App));`
  const result = await build({
    stdin: { contents: entry, resolveDir: appRoot, sourcefile: 'export-entry.mjs' },
    bundle: true, write: false, format: 'iife', platform: 'browser', target: 'es2020', jsx: 'automatic',
    nodePaths: packaged ? [vendor] : [],
    logLevel: 'silent',
    minify: true, legalComments: 'inline', define: { 'process.env.NODE_ENV': '"production"' },
    plugins: [{ name: 'canvas-only', setup(b) {
      b.onResolve({ filter: /.*/, namespace: 'canvas-source' }, args => {
        if (args.kind === 'dynamic-import' || !['crew/canvas','react','react/jsx-runtime','react/jsx-dev-runtime'].includes(args.path)) {
          return { errors: [{ text: 'Standalone Canvas cannot import ' + args.path }] }
        }
        return null
      })
      b.onResolve({ filter: /^canvas:source$/ }, () => ({ path: 'source', namespace: 'canvas-source' }))
      b.onResolve({ filter: /^crew\/canvas$/ }, () => ({ path: 'shim', namespace: 'canvas-shim' }))
      b.onLoad({ filter: /.*/, namespace: 'canvas-source' }, () => ({ contents: source, loader: 'tsx', resolveDir: appRoot }))
      b.onLoad({ filter: /.*/, namespace: 'canvas-shim' }, () => ({ contents: shim, loader: 'js', resolveDir: appRoot }))
    } }],
  })
  // The canvas executes in an opaque-origin frame, without access to the page
  // hosting the downloaded HTML. No host bridge, credentials, or metadata enter it.
  const policy = "default-src 'none'; script-src 'unsafe-inline'; style-src 'unsafe-inline'; img-src data:; connect-src 'none'; base-uri 'none'; form-action 'none'"
  const inner = `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="${policy}"><style>body{margin:0;padding:16px;font:14px system-ui,sans-serif}#root{max-width:1100px;margin:auto}table{max-width:100%}input,select,button{font:inherit}pre{white-space:pre-wrap}details{margin:8px 0}</style></head><body><div id="root">Loading canvas…</div><script>${scriptSafe(result.outputFiles[0].text)}</script></body></html>`
  return `<!doctype html><html><head><meta charset="utf-8"><meta name="viewport" content="width=device-width,initial-scale=1"><meta http-equiv="Content-Security-Policy" content="${policy}; frame-src 'self' about:"><title>${escapeHtml(name)}</title><style>html,body,iframe{width:100%;height:100%;margin:0;border:0;display:block}</style></head><body><iframe title="Standalone Canvas" sandbox="allow-scripts allow-popups allow-popups-to-escape-sandbox" srcdoc="${escapeHtml(inner)}"></iframe></body></html>`
}

// A packaged app can run through a filesystem alias (for example a temporary
// directory on macOS). Compare real paths so its CLI still executes.
if (process.argv[1] && existsSync(process.argv[1]) &&
    realpathSync(resolve(process.argv[1])) === realpathSync(fileURLToPath(import.meta.url))) {
  try {
    const chunks = []
    for await (const chunk of process.stdin) chunks.push(chunk)
    const payload = Buffer.concat(chunks)
    if (payload.length > 4 * 1024 * 1024) throw new Error('Canvas export input exceeds 4 MiB')
    process.stdout.write(await exportHtml(JSON.parse(payload.toString('utf8'))))
  } catch (error) {
    process.stderr.write(String(error.message || error) + '\n')
    process.exitCode = 1
  }
}
