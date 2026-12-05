import { test } from 'node:test';
import assert from 'node:assert/strict';
import { medicalFileError, stageMedicalFiles, stagedMedicalFiles, uploadStagedMedicalFiles } from '../src/lib/medicalFiles.js';

test('giữ lại đúng phần chưa tải nếu đăng ký thành công nhưng tải tệp lỗi giữa chừng', async () => {
  const files = [{name:'a.pdf',size:20},{name:'b.png',size:30}];
  stageMedicalFiles(files);
  await assert.rejects(uploadStagedMedicalFiles({uploadMedicalDocument: async (f) => { if(f.name==='b.png')throw new Error('offline'); }}));
  assert.deepEqual(stagedMedicalFiles(),[files[1]]);
  await uploadStagedMedicalFiles({uploadMedicalDocument: async () => {}});
  assert.deepEqual(stagedMedicalFiles(),[]);
});
test('chặn tệp rỗng, sai loại hoặc quá kích thước trước khi gửi', () => {
  assert.equal(medicalFileError([{name:'scan.exe',size:1}]),'type');
  assert.equal(medicalFileError([{name:'scan.pdf',size:0}]),'size');
  assert.equal(medicalFileError([{name:'scan.pdf',size:11*1024*1024}]),'size');
  assert.equal(medicalFileError([{name:'scan.pdf',size:200}]),'');
});
