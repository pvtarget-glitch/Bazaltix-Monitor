'use strict'
const $=id=>document.getElementById(id)
const publicView=location.pathname==='/status'
const labels={up:'Доступен',down:'Недоступен',warning:'Сбой',paused:'Пауза',unknown:'Нет данных'}
const stamp=at=>at?new Date(at*1000).toLocaleString('ru',{day:'numeric',month:'short',hour:'2-digit',minute:'2-digit'}):'—'
let token=sessionStorage.getItem('monitor'),data,tab='all',timer,seq=0
function el(tag,text='',cls=''){
  const n=document.createElement(tag);n.textContent=text;n.className=cls;return n
}
function button(text,action,cls=''){
  const b=el('button',text,cls);b.type='button'
  b.onclick=async()=>{b.disabled=true;try{await action()}finally{b.disabled=false}}
  return b
}
function notify(text){
  if($('modal').open){$('error').textContent=text;return}
  clearTimeout(timer);$('notice').hidden=false;$('notice').textContent=text
  timer=setTimeout(()=>$('notice').hidden=true,5000)
}
window.onunhandledrejection=e=>notify(e.reason?.message||'Ошибка запроса')
function theme(light){
  document.documentElement.dataset.theme=light?'light':'dark'
  localStorage.setItem('monitor.theme',light?'light':'dark')
  $('theme').textContent=light?'Тёмная':'Светлая'
}
theme(localStorage.getItem('monitor.theme')==='light')
$('theme').onclick=()=>theme(document.documentElement.dataset.theme!=='light')
async function api(path,method='GET',body){
  const headers={'Content-Type':'application/json'}
  if(token&&!publicView)headers.Authorization='Bearer '+token
  const r=await fetch('/api/'+path,{method,headers,body:JSON.stringify(body)})
  if(!r.ok){
    if(r.status===401&&token&&!publicView){sessionStorage.removeItem('monitor');location.reload()}
    const e=await r.json().catch(()=>({}))
    throw Object.assign(Error(typeof e.detail==='string'?e.detail:'Проверьте введённые данные'),{status:r.status})
  }
  return r.json()
}
function modal(title,...nodes){
  $('heading').textContent=title;$('body').replaceChildren(...nodes);$('error').textContent=''
  if(!$('modal').open)$('modal').showModal()
}
$('close').onclick=()=>$('modal').close()
$('login').onsubmit=async e=>{
  e.preventDefault()
  token=(await api('login','POST',{password:e.target.elements.password.value})).token
  e.target.reset();sessionStorage.setItem('monitor',token);await load()
}
$('logout').onclick=async()=>{
  try{await api('logout','POST')}finally{sessionStorage.removeItem('monitor');location.reload()}
}
function metric(value,label,cls=''){
  const box=el('section','','bz-card')
  box.append(el('small',label),el('b',value,cls));return box
}
function pair(value,sub,cls=''){
  const n=el('div','',cls);n.append(el('b',value),el('small',sub));return n
}
function bars(samples){
  const n=el('div','','signal')
  for(let i=samples.length-60;i<samples.length;i++){
    const s=samples[i],bar=el('i','',s?s.ok?'yes':'no':'')
    if(s)bar.title=stamp(s.at)+' · '+(s.detail||labels[s.ok?'up':'down'])+' · '+s.ms+' мс'
    n.append(bar)
  }
  return n
}
function render(){
  const list=$('list'),items=data.items
  const count=status=>items.filter(s=>s.status===status).length
  $('metrics').replaceChildren(metric(items.length,'Всего сервисов'),metric(count('up'),'Доступны','up'),
    metric(count('down')+count('warning'),'Со сбоями','down'),metric(count('paused'),'Обслуживание','paused'))
  list.replaceChildren();$('filters').hidden=tab!=='all'
  if(tab==='issues'){
    for(const ev of data.events){
      const row=el('div','','row event bz-card')
      row.append(el('b',ev.name),el('span',ev.detail,ev.kind==='tls'?'warning':ev.kind),el('small',stamp(ev.at),'push'))
      if(ev.ticket&&ev.desk){
        const link=el('a','Desk #'+ev.ticket)
        link.href=ev.desk+'/#ticket='+ev.ticket;link.target='_blank';link.rel='noopener noreferrer';row.append(link)
      }
      if(ev.due!=null)row.append(el('small',!ev.desk?'Изменился адрес Desk':ev.attempts>=5?'Ошибка доставки в Desk':'В очереди Desk'))
      list.append(row)
    }
    if(!list.children.length)list.append(el('p','Инцидентов и предупреждений пока нет.','empty bz-card'))
    return
  }
  if(tab==='channels'){
    const box=el('div','','bz-card')
    box.append(el('h2','Каналы оповещений'),el('p',data.channels.join(' · ')||'Каналы не настроены'),
      el('p','Укажите TELEGRAM_TOKEN и TELEGRAM_CHAT или настройки SMTP в .env и перезапустите Monitor.'),
      el('p','После заданного числа сбоев придёт одно уведомление. При восстановлении — длительность простоя. Предупреждение TLS приходит за 14 дней до истечения сертификата.'))
    const tests=el('div','','row')
    for(const c of [...data.channels,...(data.desk?['Desk']:[])])tests.append(button('Проверить '+c,async()=>{
      await api('notifications/test/'+c,'POST')
      notify(c==='Desk'?'Desk принял ключ. Обращение не создавалось.':'Тест отправлен · '+c)
    }))
    box.append(el('p',data.desk?'Desk настроен. Выберите проверки для автоматического создания обращений.':'Подключите Desk через карту Hub или задайте DESK_URL и DESK_KEY в .env.'),tests)
    if(data.failed)box.append(el('p','Не доставлено после пяти попыток · '+data.failed,'danger'),
      button('Повторить отправку',async()=>{const r=await api('notifications/retry','POST');notify('В очереди · '+r.count);await load()}))
    list.append(box);return
  }
  for(const s of items){
    if($('filter').value&&s.status!==$('filter').value)continue
    if(![s.name,s.target||''].join(' ').toLowerCase().includes($('query').value.toLowerCase()))continue
    const node=publicView?el('article','','service bz-card'):button('',()=>detail(s),'service bz-card')
    const last=s.samples.at(-1),tls=s.expires?Math.ceil((s.expires-data.time)/86400):null
    const caption=publicView?stamp(s.last):s.kind.toUpperCase()+' · '+s.target
    node.append(pair(s.name,caption,'identity'),el('span',labels[s.status],'tag '+s.status),bars(s.samples),
      pair(s.uptime==null?'—':s.uptime+'%','За 24 часа'),pair(last?.ok?last.ms+' мс':'—',tls!==null&&tls<=14?'TLS · '+tls+' дн.':'Отклик',tls!==null&&tls<=14?'warning':''))
    list.append(node)
  }
  if(!list.children.length){
    const box=el('div','','empty bz-card')
    box.append(el('h2',items.length?'Совпадений нет':publicView?'Нет опубликованных сервисов':'Добавьте первый сервис'))
    if(!items.length&&!publicView)box.append(el('p','Укажите URL сайта, TCP-порт или доменное имя. Можно найти приложения Bazaltix на этом компьютере.'),button('Добавить проверку',()=>editor(),'primary'))
    list.append(box)
  }
}
async function load(){
  const id=++seq
  const result=await api(publicView?'status':'dashboard')
  if(id!==seq)return
  data=result
  $('login').hidden=true;$('dashboard').hidden=false
  $('tabs').hidden=$('tools').hidden=$('logout').hidden=publicView
  $('title').textContent=publicView?'Статус сервисов':'Обзор сервисов'
  $('version').textContent=publicView?'':'v'+data.version
  $('updated').textContent='Обновлено '+stamp(data.time)
  render()
  const match=location.hash.match(/^#monitor=(\d+)$/)
  if(match&&!publicView){
    history.replaceState(null,'','/')
    const service=data.items.find(s=>s.id===Number(match[1]))
    if(service)await detail(service)
  }
}
for(const t of ['all','issues','channels'])$(t).onclick=()=>{
  $(tab).classList.remove('active');tab=t;$(tab).classList.add('active');render()
}
$('filter').onchange=$('query').oninput=render
function field(parent,title,value,options){
  const label=el('label',title),node=el(options?'select':'input')
  if(options)for(const [v,t] of options)node.append(new Option(t,v))
  node.required=true;node.value=value;label.append(node);parent.append(label);return node
}
async function done(){
  $('modal').close();await load()
}
function editor(s={}){
  const form=el('form'),name=field(form,'Название',s.name||'')
  name.maxLength=80
  let kind,target
  if(!s.id){
    kind=field(form,'Тип проверки','http',[['http','HTTP / HTTPS'],['tcp','TCP'],['dns','DNS']])
    target=field(form,'Адрес своего сервиса',s.target||'')
    kind.onchange=()=>target.placeholder=({http:'https://example.org/health',tcp:'localhost:5432',dns:'example.org'})[kind.value]
    kind.onchange()
  }
  const interval=field(form,'Интервал',s.interval||60,[[60,'1 минута'],[300,'5 минут'],[900,'15 минут']])
  const threshold=field(form,'Сколько сбоев подряд открывают инцидент',s.threshold||3)
  threshold.type='number';threshold.min=1;threshold.max=10
  const label=el('label'),pub=el('input');pub.type='checkbox';pub.checked=!!s.public
  label.append(pub,' Показать название и статистику на странице статуса')
  const submit=el('button','Сохранить','primary')
  const desk=el('input'),route=el('label')
  desk.type='checkbox';desk.checked=!!s.desk;desk.disabled=!data.desk&&!s.desk
  route.append(desk,' Создавать обращение в Desk при сбое и закрывать при восстановлении')
  form.append(label,route,submit)
  form.onsubmit=async e=>{
    e.preventDefault();submit.disabled=true
    const body={name:name.value,interval:+interval.value,threshold:+threshold.value,public:pub.checked,desk:desk.checked}
    try{
      if(s.id)await api('monitors/'+s.id,'PUT',body)
      else await api('monitors','POST',{...body,kind:kind.value,target:target.value})
      await done()
      if(!s.id)setTimeout(()=>{if(token)load()},1800)
    }finally{submit.disabled=false}
  }
  modal(s.id?'Настроить проверку':'Новая проверка',form)
}
$('add').onclick=()=>editor()
$('discover').onclick=async()=>{
  modal('Приложения Bazaltix',el('p','Проверяем стандартные адреса на этом компьютере…'))
  const container=$('body').firstChild
  const found=await api('discover','POST')
  if(!container.isConnected||!$('modal').open)return
  container.textContent=found.length?'Выберите сервис для добавления.':'Приложения не найдены. Проверьте адреса и порты в .env.'
  for(const s of found){
    const row=el('div','','row entry')
    row.append(pair(s.name,s.target),data.items.some(x=>x.target===s.target)?el('small','Добавлено'):button('Добавить',()=>editor(s)))
    $('body').append(row)
  }
}
function chart(rows){
  const root=document.createElementNS('http://www.w3.org/2000/svg','svg')
  root.setAttribute('viewBox','0 0 540 140')
  const max=Math.max(1,...rows.map(r=>r.ms))
  const width=540/rows.length
  rows.forEach((s,i)=>{
    const rect=document.createElementNS(root.namespaceURI,'rect'),tip=document.createElementNS(root.namespaceURI,'title')
    tip.textContent=stamp(s.at)+' · '+s.ms+' мс · проверок '+s.n
    const h=4+125*s.ms/max
    for(const [k,v] of Object.entries({x:i*width,y:135-h,width:width*.86,height:h,fill:s.ok?'var(--bz-success)':'var(--bz-accent)'}))rect.setAttribute(k,v)
    rect.append(tip);root.append(rect)
  })
  return root
}
function schedule(s){
  const form=el('form')
  const local=t=>{
    const d=new Date(t*1000)
    return new Date(d.getTime()-d.getTimezoneOffset()*60000).toISOString().slice(0,16)
  }
  const start=field(form,'Начало',local(s.window_start>data.time?s.window_start:data.time+3600))
  const end=field(form,'Окончание',local(s.window_end>data.time?s.window_end:data.time+7200))
  start.type=end.type='datetime-local'
  const save=el('button','Запланировать','primary'),url='monitors/'+s.id+'/maintenance'
  form.append(el('p','Время браузера · '+Intl.DateTimeFormat().resolvedOptions().timeZone+'. Разовый интервал до семи суток. Проверки в этот период пропускаются.'),save)
  if(s.window_end>data.time)form.append(button('Отменить обслуживание',async()=>{await api(url,'PUT',{start:0,end:0});await done()}))
  form.onsubmit=async e=>{
    e.preventDefault();save.disabled=true
    try{
      const payload={start:Date.parse(start.value)/1000,end:Date.parse(end.value)/1000}
      if(local(payload.start)!==start.value||local(payload.end)!==end.value)return notify('Проверьте переход на летнее время')
      await api(url,'PUT',payload);await done()
    }finally{save.disabled=false}
  }
  modal('Обслуживание · '+s.name,form)
}
async function detail(s){
  const url='monitors/'+s.id,last=s.samples.at(-1)
  const period=el('select'),plot=el('div'),tools=el('div','','row')
  period.setAttribute('aria-label','Период')
  for(const days of [1,7,30])period.append(new Option(days===1?'24 часа':days+' дней',days))
  period.onchange=async()=>{
    const days=period.value,rows=await api(url+'/history?days='+days)
    if(days!==period.value)return
    plot.replaceChildren(rows.length?chart(rows):el('p','Пока нет измерений'))
    if(rows.length)plot.append(el('small','Средний отклик по интервалам · максимум '+Math.max(...rows.map(r=>r.ms))+' мс · красным отмечены сбои'))
  }
  tools.append(button('Настроить',()=>editor(s)),button('Обслуживание по расписанию',()=>schedule(s)))
  if(s.pause>data.time)tools.append(button('Возобновить',async()=>{await api(url+'/pause?minutes=0','POST');await done()}))
  else{
    const pause=el('select');pause.setAttribute('aria-label','Обслуживание')
    for(const [v,t] of [[30,'30 минут'],[120,'2 часа'],[1440,'24 часа']])pause.append(new Option(t,v))
    tools.append(pause,button('Приостановить',async()=>{await api(url+'/pause?minutes='+pause.value,'POST');await done()}))
  }
  tools.append(button('Удалить',async()=>{
    if(!confirm('Удалить проверку «'+s.name+'» и всю её историю?'))return
    try{await api(url,'DELETE')}
    catch(e){
      if(e.status!==409)throw e
      if(!confirm('Есть незавершённый инцидент. События в очереди будут потеряны. Открытое обращение в Desk придётся закрыть вручную. Всё равно удалить?'))return
      await api(url+'?abandon=true','DELETE')
    }
    await done()
  },'danger'))
  modal(s.name,el('p',s.target),el('span',labels[s.status],'tag '+s.status),
    el('p',s.pause>data.time?'Пауза до '+stamp(s.pause):[last?.detail,stamp(s.last),'Интервал '+s.interval/60+' мин',s.public?'Публично':'Приватно'].filter(Boolean).join(' · ')),
    el('p',s.window_end>data.time?'Обслуживание · '+stamp(s.window_start)+' — '+stamp(s.window_end):''),
    el('p',s.desk?'Автоматические обращения в Desk включены':''),
    el('p',s.expires?'Сертификат действует до '+stamp(s.expires):''),el('h2','Время отклика'),period,plot,tools)
  await period.onchange()
}
if(publicView||token)load()
else $('login').hidden=false
setInterval(()=>{if(!document.hidden&&(publicView||token))load()},15000)
