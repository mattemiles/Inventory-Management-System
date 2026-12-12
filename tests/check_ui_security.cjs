const vm=require('vm'), fs=require('fs');
const root={innerHTML:''}, modal={addEventListener(){},dataset:{}};
const context={console,URLSearchParams,FormData,Set,setTimeout,clearTimeout,
 document:{querySelector:s=>s==='#root'?root:s==='#modal'?modal:null,addEventListener(){},documentElement:{dataset:{},style:{setProperty(){}}}},
 localStorage:{getItem:()=>null,setItem(){}},matchMedia:()=>({matches:false})};
context.window=context;context.globalThis=context;vm.createContext(context);
let source=fs.readFileSync('static/app.js','utf8').replace(/boot\(\);\s*$/,'');
vm.runInContext(source,context);
vm.runInContext(`
user={name:'<img src=x onerror=alert(1)>',username:'tester',role:'admin'};
appVersion='1.1.6';page='assets';
current={tag:'<svg onload=alert(1)>',description:'<img src=x onerror=alert(1)>',attachments:[],history:[],cost:'2',status:'Available',notes:'<script>alert(1)</script>'};
const detail=equipmentDetail();
if(detail.includes('<script>alert(1)</script>')||detail.includes('<svg onload=')||detail.includes('<img src=x'))throw Error('Stored markup executed in equipment HTML');
shell(detail,'Equipment');
`,context);
if(root.innerHTML.includes('<img src=x')||!root.innerHTML.includes('&lt;img'))throw Error('User name was not escaped');
if(!root.innerHTML.includes('Version 1.1.6'))throw Error('Version is stale');
console.log('Actual equipment and header rendering escaped stored HTML payloads.');
