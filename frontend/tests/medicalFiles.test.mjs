import { test } from 'node:test';
import assert from 'node:assert/strict';
import { medicalFileError, prepareMedicalProfile, stageMedicalFiles, stagedMedicalFiles, uploadStagedMedicalFiles } from '../src/lib/medicalFiles.js';

test('giữ lại đúng phần chưa tải nếu đăng ký thành công nhưng tải tệp lỗi giữa chừng', async () => {
  const files = [{name:'a.pdf',size:20},{name:'b.png',size:30}];
  stageMedicalFiles(files);
  await assert.rejects(uploadStagedMedicalFiles({uploadMedicalDocuments: async () => ({accepted:[{id:'1'}], rejected:[{filename:'b.png',reason:'Ảnh trống.'}]})}),
    {code:'MEDICAL_FILES_REJECTED', message:'b.png: Ảnh trống.'});
  assert.deepEqual(stagedMedicalFiles(),[files[1]]);
  await uploadStagedMedicalFiles({uploadMedicalDocuments: async () => ({accepted:[{id:'2'}], rejected:[]})});
  assert.deepEqual(stagedMedicalFiles(),[]);
});
test('nhiều tệp được gửi theo lô tối đa 10', async () => {
  stageMedicalFiles(Array.from({length:12},(_, i)=>({name:`${i}.png`,size:1})));
  const sizes=[];
  await uploadStagedMedicalFiles({uploadMedicalDocuments: async (batch) => { sizes.push(batch.length); return {accepted:[], rejected:[]}; }});
  assert.deepEqual(sizes,[10,2]);
});
test('chuyển mục tiêu y tế cần đồng ý và tài liệu nháp trước khi lưu hồ sơ', async () => {
  let touched=false;
  const api={medicalDocuments:async()=>{touched=true;return[];}};
  await assert.rejects(prepareMedicalProfile(api,{files:[],consent:false,required:true}),{code:'MEDICAL_CONSENT_REQUIRED'});
  assert.equal(touched,false);
  await assert.rejects(prepareMedicalProfile(api,{files:[],consent:true,required:true}),{code:'MEDICAL_DOCUMENTS_REQUIRED'});
  await assert.rejects(prepareMedicalProfile({medicalDocuments:async()=>[{review_id:'old-review'}]},{files:[],consent:true,required:true}),{code:'MEDICAL_DOCUMENTS_REQUIRED'});
  await prepareMedicalProfile({medicalDocuments:async()=>[{review_id:null}]},{files:[],consent:true,required:true});
});
test('lỗi tải giấy ở Hồ sơ giữ phần chưa tải để thử lại, không vượt qua bước chuẩn bị', async () => {
  const files=[{name:'first.pdf',size:1},{name:'second.png',size:1}];
  let remaining;
  await assert.rejects(prepareMedicalProfile({uploadMedicalDocuments:async()=>({accepted:[{id:'1'}],rejected:[{filename:'second.png',reason:'x'}]})},
    {files,consent:true,required:true,onPendingFiles:value=>{remaining=value;}}));
  assert.deepEqual(remaining,[files[1]]);
  const order=[];
  await prepareMedicalProfile({uploadMedicalDocuments:async()=>{order.push('upload');return{accepted:[],rejected:[]};},medicalDocuments:async()=>{order.push('list');return[{review_id:null}];}},
    {files:remaining,consent:true,required:true,onPendingFiles:value=>{remaining=value;}});
  assert.deepEqual(order,['upload','list']);
  assert.deepEqual(remaining,[]);
});
test('chặn tệp rỗng, sai loại hoặc quá kích thước trước khi gửi', () => {
  assert.equal(medicalFileError([{name:'scan.exe',size:1}]),'type');
  assert.equal(medicalFileError([{name:'scan.pdf',size:0}]),'size');
  assert.equal(medicalFileError([{name:'scan.pdf',size:11*1024*1024}]),'size');
  assert.equal(medicalFileError([{name:'scan.pdf',size:200}]),'');
});
