// Tệp đăng ký chỉ giữ trong bộ nhớ, không ghi giấy tờ y tế vào localStorage.
let staged = [];
export const stageMedicalFiles = (files) => { staged = [...files]; };
export const stagedMedicalFiles = () => [...staged];
export const MEDICAL_BATCH = 10;

// Gửi theo lô; tệp bị máy chủ từ chối được giữ lại để người dùng thay tệp khác.
export async function uploadStagedMedicalFiles(api) {
  const accepted = [];
  const rejected = [];
  const kept = [];
  while (staged.length) {
    const batch = staged.slice(0, MEDICAL_BATCH);
    const result = await api.uploadMedicalDocuments(batch);
    const names = result.rejected.map((item) => item.filename);
    batch.forEach((file) => {
      const at = names.indexOf(file.name);
      if (at >= 0) { names.splice(at, 1); kept.push(file); }
    });
    accepted.push(...result.accepted);
    rejected.push(...result.rejected);
    staged = staged.slice(batch.length);
  }
  staged = kept;
  if (rejected.length) {
    const message = rejected.map((item) => `${item.filename}: ${item.reason}`).join(' ');
    throw Object.assign(new Error(message), {code: 'MEDICAL_FILES_REJECTED', accepted, rejected});
  }
  return accepted;
}

export function medicalFileError(files) {
  if (files.length > MEDICAL_BATCH) return 'limit';
  if (files.some((f) => !/\.(pdf|jpe?g|png|webp)$/i.test(f.name))) return 'type';
  if (files.some((f) => !f.size || f.size > 10 * 1024 * 1024)) return 'size';
  return '';
}

// Tải giấy trước khi lưu mục tiêu MEDICAL; lỗi tải không làm hồ sơ đổi mục tiêu.
export async function prepareMedicalProfile(api, {files, consent, required, onPendingFiles = () => {}}) {
  if (!required && !files.length) return;
  if (!consent) {
    throw Object.assign(new Error('MEDICAL_CONSENT_REQUIRED'), {code:'MEDICAL_CONSENT_REQUIRED'});
  }
  if (files.length) {
    stageMedicalFiles(files);
    try { await uploadStagedMedicalFiles(api); }
    finally { onPendingFiles(stagedMedicalFiles()); }
  }
  if (required) {
    const documents = await api.medicalDocuments();
    if (!documents.some(document => !document.review_id)) {
      throw Object.assign(new Error('MEDICAL_DOCUMENTS_REQUIRED'), {code:'MEDICAL_DOCUMENTS_REQUIRED'});
    }
  }
}
