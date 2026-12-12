const fs=require('fs'),vm=require('vm'),assert=require('assert');
const fields={};
function field(){let html='';return {get innerHTML(){return html},set innerHTML(v){html=v},get textContent(){return html},set textContent(v){html=v}}}
for(const name of ['root','modal-body','modal-title','modal-submit','modal-error','modal-form'])fields['#'+name]=field();
const closeListeners=[];
const modal={open:false,dataset:{},addEventListener:(name,fn)=>{if(name==='close')closeListeners.push(fn)},showModal(){this.open=true},close(){this.open=false}};
fields['#modal']=modal;
const context={console,Set,FormData,setTimeout,clearTimeout,document:{querySelector:s=>fields[s]||null,addEventListener(){},documentElement:{dataset:{},style:{setProperty(){}}}},localStorage:{getItem:()=>null},matchMedia:()=>({matches:false})};
context.window=context;context.globalThis=context;vm.createContext(context);
vm.runInContext(fs.readFileSync('static/app.js','utf8').replace(/boot\(\);\s*$/,''),context);
// A queued password-dialog close event arrives after opening the code dialog.
vm.runInContext("openModal('Confirm password','password form',async()=>{});modal.close();showRecoveryCode('AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA')",context);
for(const listener of closeListeners)listener();
assert(fields['#modal-body'].innerHTML.includes('AAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAAA'),'A delayed close event erased the displayed recovery code');
modal.close();for(const listener of closeListeners)listener();
assert.equal(fields['#modal-body'].textContent,'','A closed dialog retained its recovery code');
vm.runInContext("openModal('Another form','new contents',async()=>{})",context);
for(const listener of closeListeners)listener();
assert.equal(fields['#modal-body'].innerHTML,'new contents');
console.log('Recovery dialog survives a delayed close event and clears the secret after its own close.');
