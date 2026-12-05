import test from 'node:test';
import assert from 'node:assert/strict';
import {LANGUAGES,nextLanguage,normalizeLanguage} from '../src/lib/languageCycle.js';

test('người dùng mới hoặc dữ liệu lưu không hợp lệ mặc định tiếng Việt',()=>{
  for(const saved of [null,undefined,'','fr','VN']) assert.equal(normalizeLanguage(saved),'vi');
  for(const item of LANGUAGES) assert.equal(normalizeLanguage(item.value),item.value);
});
test('mỗi lần bấm chuyển VN → EN → 中文 → VN, không cần danh sách chọn',()=>{
  let value='vi';
  const result=[];
  for(let count=0;count<6;count++){value=nextLanguage(value);result.push(value);}
  assert.deepEqual(result,['en','zh','vi','en','zh','vi']);
  assert.deepEqual(LANGUAGES.map(item=>item.code),['VN','EN','中文']);
});
