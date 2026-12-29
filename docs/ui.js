"use strict"
const $ = id => document.getElementById(id)
const runs = window.samples.slice()
const suite = new Map(runs.flatMap(run => run.rows.map(r=>[r.id,r])))
const dash = "—"
const el = (tag, text="", cls="") => {
  const node = document.createElement(tag)
  node.textContent = text
  node.className = cls
  return node
}
const value = (x, formatter) => x == null ? dash : formatter(x)
const accuracy = n => (n*100).toFixed(1)+"%"
const tag = row => !row ? "na" : row.passed ? "pass" : "miss"
const number = i => String(i+1).padStart(2,"0")
let task="route", filter="all", selected=null

function summarize(rows) {
  const n = rows.length, correct = rows.filter(r=>r.passed).length
  const ms = rows.map(r=>r.ms).filter(Number.isFinite).sort((a,b)=>a-b)
  const sum = key => n && rows.every(r=>r[key]!=null) ? rows.reduce((s,r)=>s+r[key],0) : null
  return {n, correct, score:n ? correct/n : null, p95:ms[Math.ceil(ms.length*.95)-1],
    tokens:sum("tokens"), cost:sum("cost_usd"), errors:rows.filter(r=>r.error).length}
}

function metrics(id, rows, before) {
  const m = summarize(rows)
  const score = el("div","","score")
  score.append(el("b",value(m.score,accuracy)),el("span",m.n ? m.correct+" / "+m.n+" passed" : "No results","hint"))
  if(before?.n && m.n) {
    const diff = (m.score-before.score)*100
    score.append(el("em",(diff>0?"+":"")+diff.toFixed(1)+" pp"))
  }
  const items = el("dl")
  for(const [name, result] of [
    ["P95 · MS",value(m.p95,x=>String(+x.toFixed(4)))],
    ["TOKENS",value(m.tokens,x=>x.toLocaleString("en-US"))],
    ["COST · USD",value(m.cost,x=>"$"+Number(x.toFixed(8)))],
    ["ERRORS",m.n ? m.errors : dash]
  ]) {
    const cell = el("div")
    cell.append(el("dt",name),el("dd",result))
    items.append(cell)
  }
  $("metrics-"+id).replaceChildren(score,items)
  return m
}

function configure(aIndex,bIndex){
  const valid = runs.map((run,i)=>run.rows.some(r=>r.task===task)?i:-1).filter(i=>i>=0)
  const b = valid.includes(bIndex)?bIndex:valid[1]??valid[0]
  const a = valid.includes(aIndex)&&aIndex!==b?aIndex:valid.find(i=>i!==b)
  for(const [id,idx] of [["a",a],["b",b]]) {
    const select = $(id)
    select.replaceChildren(...valid.map(i=>new Option(runs[i].name+(i>=window.samples.length?" · import":""),i)))
    if(idx===undefined) select.add(new Option("No comparison",-1))
    select.value=String(idx??-1)
    select.disabled=valid.length<2
    select.onchange=()=>configure(id==="a"?+select.value:select.value===String(a)?b:a,
                                   id==="b"?+select.value:select.value===String(b)?a:b)
  }
  $("swap").disabled=a===undefined
  $("swap").onclick=()=>configure(b,a)
  selected=null
  filter="all"
  render()
}

function inspect(item, a, b){
  const panel = $("inspector")
  panel.replaceChildren()
  $("case").textContent=""
  if(!item) {
    panel.append(el("p","No matching cases. Choose another filter.","hint"))
    return
  }
  const {index, row, left, right}=item
  $("case").textContent="#"+number(index)+" · "+row.lang.toUpperCase()+" · "+row.id
  panel.append(el("p","PROMPT","mini"),el("div",row.query,"query"),el("p","EXPECTED","mini"),el("div",row.answer,"answer"))
  for(const [side,run,result] of [["A",a,left],["B",b,right]]){
    const section=el("section")
    const head=el("div","","row")
    head.append(el("span",side+" · "+(run?.name??dash),"mini"),
      el("span",!result?"No run":result.error?"Error":result.passed?"Pass":"Miss","badge "+tag(result)))
    section.append(head,el("div",result?.error || result?.prediction || (result?"(empty)":dash),"answer"))
    panel.append(section)
  }
}

function render(){
  const a = runs[+$("a").value], b = runs[+$("b").value]
  for(const t of ["route","check"]) $(t).setAttribute("aria-pressed",String(t===task))
  const rows = run => (run?.rows||[]).filter(r=>r.task===task)
  const before = metrics("a",rows(a))
  metrics("b",rows(b),before)
  const cases = rows(b).map((right,index)=>{
    const left=rows(a).find(r=>r.id===right.id)
    return {index, row:right, left,right, all:true, fail:!right.passed, fixed:left&&!left.passed&&right.passed, regression:left?.passed&&!right.passed}
  })
  $("paired").textContent=cases.filter(c=>c.left).length+" paired"
  for(const [k,label] of Object.entries({all:"All",fail:"B misses",fixed:"Fixes",regression:"Regressions"})){
    const button=$(k)
    button.textContent=label+" · "+cases.filter(c=>c[k]).length
    button.setAttribute("aria-pressed",String(filter===k))
    button.onclick=()=>{ filter=k;selected=null;render() }
  }
  const shown=cases.filter(c=>c[filter])
  const active=shown.find(c=>c.row.id===selected)||shown.find(c=>c.regression&&c.row.lang==="en")||shown.find(c=>c.fail)||shown[0]
  const matrix=$("matrix")
  matrix.replaceChildren()
  for(const item of shown){
    const {index,row,left,right}=item
    const button=el("button")
    button.append(el("span",number(index)),el("i","",tag(left)),el("i","",tag(right)))
    button.title=row.query
    button.setAttribute("aria-label","Case "+number(index)+", A "+tag(left)+", B "+tag(right)+", "+row.query)
    button.setAttribute("aria-pressed",String(item===active))
    button.onclick=()=>{
      selected=row.id
      for(const child of matrix.children)child.setAttribute("aria-pressed",String(child===button))
      inspect(item,a,b)
    }
    matrix.append(button)
  }
  if(!shown.length)matrix.append(el("p","No cases in this filter.","hint"))
  inspect(active,a,b)
  $("note").textContent=task==="route"?
    "Routing measures skill selection, including out-of-scope requests. Fixes and regressions use matching case IDs.":
    "Checks grade single-step answers separately. Both lexical routers only support routing. Import a compatible run to compare against the recording."
}

function validRun(run){
  if(run?.suite!==runs[0].suite||typeof run.name!=="string"||!run.name.trim()||run.name.length>128||
      !Array.isArray(run.rows)||run.rows.length!==suite.size)return false
  const seen=new Set()
  for(const r of run.rows){
    const ref=suite.get(r?.id)
    if(!ref||seen.has(r.id)||["task","lang","query","answer"].some(k=>r[k]!==ref[k])||
        typeof r.prediction!=="string"||typeof r.passed!=="boolean"||
        (r.error!=null && typeof r.error!=="string"))return false
    if(["ms","cost_usd","tokens"].some(k=>r[k]!=null&&(!Number.isFinite(r[k])||r[k]<0)))return false
    seen.add(r.id)
  }
  return true
}

$("import").onclick=()=>$("file").click()
$("file").onchange=async()=>{
  const file=$("file").files[0]
  if(!file)return
  try{
    if(file.size>5000000)throw Error()
    const imported=JSON.parse(await file.text())
    if(!validRun(imported))throw Error()
    imported.rows=[...suite.keys()].map(id=>imported.rows.find(r=>r.id===id))
    runs[window.samples.length]=imported
    $("alert").textContent=""
    configure(task==="check"?2:0,window.samples.length)
  }catch{
    $("alert").textContent="Choose a matching SkillBench score or local JSON file under 5 MB. Current results preserved."
  }finally{
    $("file").value=""
  }
}
for(const t of ["route","check"]) $(t).onclick=()=>{
  task=t
  configure(t==="route"?0:2,t==="route"?1:3)
}
configure(0,1)
