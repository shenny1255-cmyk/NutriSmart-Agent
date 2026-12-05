import { test } from 'node:test';
import assert from 'node:assert/strict';
import { medicalFileError, prepareMedicalProfile, stageMedicalFiles, stagedMedicalFiles, uploadStagedMedicalFiles } from '../src/lib/medicalFiles.js';

test('giữ lại đúng phần chưa tải nếu đăng ký thành công nhưng tải tệp lỗi giữa chừng', async () => {
  const files = [{name:'a.pdf',size:20},{name:'b.png',size:30}];
  stageMedicalFiles(files);
  await assert.rejects(uploadStagedMedicalFiles({uploadMedicalDocument: async (f) => { if(f.name==='b.png')throw new Error('offline'); }}));
  assert.deepEqual(stagedMedicalFiles(),[files[1]]);
  await uploadStagedMedicalFiles({uploadMedicalDocument: async () => {}});
  assert.deepEqual(stagedMedicalFiles(),[]);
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
  await assert.rejects(prepareMedicalProfile({uploadMedicalDocument:async file=>{if(file===files[1])throw new Error('offline');}},
    {files,consent:true,required:true,onPendingFiles:value=>{remaining=value;}}));
  assert.deepEqual(remaining,[files[1]]);
  const order=[];
  await prepareMedicalProfile({uploadMedicalDocument:async()=>{order.push('upload');},medicalDocuments:async()=>{order.push('list');return[{review_id:null}];}},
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
