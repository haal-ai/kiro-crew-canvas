import { H1, Table, Button, useCanvasState, useHostTheme, useCanvasAction } from 'crew/canvas'
import { useState } from 'react'
// >>> canvas:data
const rows = [{name:'Alpha',count:3}, {name:'Beta',count:7}]
// <<< canvas:data
export default function Generic() {
  const t = useHostTheme()
  const [tab, setTab] = useState('Table')
  const [filter, setFilter] = useState('')
  const [count, setCount] = useCanvasState('count', 0)
  const action = useCanvasAction()
  return <div style={{background:t.bg.editor,color:t.text.primary}}>
    <H1>Generic export fixture</H1>
    <Button onClick={()=>setTab('Table')}>Table tab</Button>
    <Button onClick={()=>setTab('Evidence')}>Evidence tab</Button>
    <label>Search <input aria-label="Search" value={filter} onChange={e=>setFilter(e.target.value)}/></label>
    {tab==='Table' && <Table columns={[{key:'name',header:'Name'},{key:'count',header:'Count'}]} rows={rows.filter(r=>r.name.includes(filter))}/>}
    {tab==='Evidence' && <details><summary>Evidence detail</summary><p>Verified detail body</p></details>}
    <Button onClick={()=>{setCount(n=>n+1);setCount(n=>n+1)}}>Increment twice</Button>
    <output aria-label="Count">{count}</output>
    <Button onClick={()=>action({type:'open'})}>Host action</Button>
    <p>{'Literal </script><script>window.PWNED=true</script> stays text'}</p>
  </div>
}
