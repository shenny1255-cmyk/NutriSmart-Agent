// Tệp đăng ký chỉ giữ trong bộ nhớ, không ghi giấy tờ y tế vào localStorage.
let staged = [];
export const stageMedicalFiles = (files) => { staged = [...files]; };
export const stagedMedicalFiles = () => [...staged];
export async function uploadStagedMedicalFiles(api) {
  while (staged.length) {
    await api.uploadMedicalDocument(staged[0]);
    staged = staged.slice(1);
  }
}

export function medicalFileError(files) {
  if (files.length > 8) return 'limit';
  if (files.some((f) => !/\.(pdf|jpe?g|png)$/i.test(f.name))) return 'type';
  if (files.some((f) => !f.size || f.size > 10 * 1024 * 1024)) return 'size';
  return '';
}
