// Nếu cấu hình VITE_API_URL (ví dụ: https://nutrismart-backend.onrender.com), gọi trực tiếp backend đó.
// Khi chạy local dev với Vite proxy (/api -> localhost:8000), để trống sẽ tự động dùng tương đối '/api/v1'.
const API_BASE = import.meta.env.VITE_API_URL ? import.meta.env.VITE_API_URL.replace(/\/+$/, '') : '';
const BASE = API_BASE ? `${API_BASE}/api/v1` : '/api/v1';

// Ảnh bài viết lưu đường dẫn /api/v1/media/...; khi frontend gọi backend khác tên miền thì gắn thêm host
export function mediaUrl(path) {
  if (!path) return '';
  return path.startsWith('/') ? `${API_BASE}${path}` : path;
}

// Lỗi API mang theo status + detail để UI hiển thị đúng nguyên nhân.
// Lỗi mạng (backend không chạy) → status === undefined.
function formatApiErrorDetail(status, detail) {
  if (typeof detail === 'string' && detail.trim()) return detail;
  if (typeof detail?.message === 'string') return detail.message;
  if (Array.isArray(detail) && detail.length > 0) {
    const msgs = detail
      .map((item) => (typeof item?.msg === 'string' ? item.msg.replace(/^Value error,\s*/i, '') : ''))
      .filter(Boolean);
    if (msgs.length > 0) return msgs.join('; ');
  }
  return `HTTP ${status}`;
}

export class ApiError extends Error {
  constructor(status, detail) {
    super(formatApiErrorDetail(status, detail));
    this.name = 'ApiError';
    this.status = status;
    this.detail = detail;
  }
}

async function request(path, { method = 'GET', body, isForm, blob = false } = {}) {
  const token = localStorage.getItem('access_token');
  const headers = {};
  if (token) headers.Authorization = `Bearer ${token}`;
  if (!isForm) headers['Content-Type'] = 'application/json';

  const res = await fetch(`${BASE}${path}`, {
    method,
    headers,
    body: isForm ? body : body ? JSON.stringify(body) : undefined,
  });

  if (!res.ok) {
    let detail;
    try {
      detail = (await res.json()).detail;   // FastAPI: string, hoặc mảng lỗi 422
    } catch {
      /* body không phải JSON */
    }

    // Phiên đăng nhập hết hạn/không hợp lệ → dọn token và đưa về trang đăng nhập.
    // Chỉ áp dụng khi request CÓ gửi token; đăng nhập sai mật khẩu cũng trả 401
    // nhưng lúc đó chưa có token nên không được đá người dùng đi.
    if (res.status === 401 && token) {
      localStorage.removeItem('access_token');
      localStorage.removeItem('role');
      // Giữ lý do (vd: đã đăng nhập trên thiết bị khác) để trang đăng nhập hiển thị đúng thông báo
      try {
        if (typeof detail === 'string') sessionStorage.setItem('auth_notice', detail);
      } catch { /* sessionStorage có thể bị chặn */ }
      if (!window.location.pathname.startsWith('/login')) {
        window.location.replace('/login?expired=1');
      }
    }

    const error = new ApiError(res.status, detail);
    // Chưa có lộ trình dùng được: mở hộp thoại chung, trang gọi không cần báo lỗi thêm.
    if (res.status === 403 && String(detail?.code || '').startsWith('PLAN_')) {
      error.planBlocked = true;
      window.dispatchEvent(new CustomEvent('plan-blocked', { detail }));
    }
    throw error;
  }
  return res.status === 204 ? null : blob ? res.blob() : res.json();
}

export const api = {
  sourceOriginal: (id) => request(`/sources/${id}/original`, {blob: true}),
  medicalDocuments: () => request('/medical/documents'),
  setMedicalDocumentActive: (id, is_active) => request(`/medical/documents/${id}`, {method:'PATCH', body:{is_active}}),
  medicalAssessments: () => request('/medical/assessments'),
  reviewedHealthProfile: () => request('/medical/profile'),
  requestMedicalUpdate: ({files = [], ...body}) => {
    if (!files.length) return request('/medical/requests', {method:'POST', body:{...body, document_ids:[]}});
    const fd = new FormData();
    files.forEach(file => fd.append('files', file));
    Object.entries(body).forEach(([key,value]) => fd.append(key, String(value)));
    return request('/medical/requests/upload', {method:'POST', body:fd, isForm:true});
  },
  expertAssessmentContext: (id) => request(`/expert/medical-reviews/${id}/assessment-context`),
  publishMedicalAssessment: (id, body) => request(`/expert/medical-reviews/${id}/assessment`, {method:'PUT', body}),
  uploadMedicalDocuments: (files) => {
    const fd = new FormData(); files.forEach((file) => fd.append('files', file));
    return request('/medical/documents/batch', {method: 'POST', body: fd, isForm: true});
  },
  medicalFindings: () => request('/medical/findings'),
  medicalDocumentContent: (id) => request(`/medical/documents/${id}/content`, {blob: true}),
  expertMedicalAssistance: (id, body) => request(`/expert/medical-reviews/${id}/ai-assistance`, {method:'POST',body}),
  deleteMedicalDocument: (id) => request(`/medical/documents/${id}`, {method: 'DELETE'}),
  submitMedicalDocuments: (body) => request('/medical/submit', {method: 'POST', body}),
  expertMedicalDocuments: (id) => request(`/expert/medical-reviews/${id}/documents`),
  expertGenerateMedicalPlan: (id) => request(`/expert/medical-reviews/${id}/generate`, {method: 'POST'}),
  downloadMedicalDocument: async (id) => {
    const file = await request(`/medical/documents/${id}/content`, {blob: true});
    const url = URL.createObjectURL(file);
    const link = document.createElement('a'); link.href = url;
    link.download = `medical-${id}.${file.type.includes('pdf') ? 'pdf' : file.type.includes('png') ? 'png' : file.type.includes('webp') ? 'webp' : 'jpg'}`;
    document.body.appendChild(link); link.click(); link.remove();
    window.setTimeout(() => URL.revokeObjectURL(url), 1000);
  },
  updateAvatar: (avatar) => request('/auth/me/avatar', { method: 'PUT', body: { avatar } }),
  training: () => request('/training'),
  trainingDiary: (date) => request(`/training/diary?d=${date}`),
  mealSkipSafety: () => request('/plans/meal-skip-safety'),
  saveTraining: (payload) => request('/training', { method: 'PUT', body: payload }),
  stopTraining: () => request('/training', { method: 'DELETE' }),
  trainingProgress: (exerciseId, setsDone) => request('/training/progress', { method: 'PUT', body: { exercise_id: exerciseId, sets_done: setsDone } }),
  completeTraining: () => request('/training/complete', { method: 'POST' }),
  foodLookup: (name) => request(`/catalog/food-lookup?name=${encodeURIComponent(name)}`),
  googleChallenge: () => request('/auth/google/challenge'),
  googleLink: (body) => request('/auth/google/link', { method: 'POST', body }),
  requestPasswordReset: (email) => request('/auth/password-reset/request', { method: 'POST', body: { email } }),
  confirmPasswordReset: (body) => request('/auth/password-reset/confirm', { method: 'POST', body }),
  googleStart: (credential, challenge, mode) => request('/auth/google/start', {method: 'POST', body: {credential, challenge, mode}}),
  googleComplete: (payload) => request('/auth/google/complete', {method: 'POST', body: payload}),
  favoriteFoodRules: () => request('/catalog/food-preference-rules'),
  dailySummary: (days = 7) => request(`/tracking/summary?days=${days}`),
  activePlan: () => request('/plans/active'),
  planHistory: () => request('/plans/history'),
  planHistoryDetail: (id) => request(`/plans/history/${id}`),
  analyzeCustomPlanMeal: (id, date, slot, name) => request(`/plans/${id}/days/${date}/meals/${slot}/analyze`, { method: 'POST', body: { name } }),
  saveCustomPlanMeal: (id, date, slot, body) => request(`/plans/${id}/days/${date}/meals/${slot}/custom`, { method: 'PUT', body }),
  planMealAlternatives: (id, date, slot) => request(`/plans/${id}/days/${date}/meals/${slot}/alternatives`),
  planMealIngredients: (id, date, slot) => request(`/plans/${id}/days/${date}/meals/${slot}/ingredients`),
  removePlanMealIngredients: (id, date, slot, body) => request(`/plans/${id}/days/${date}/meals/${slot}/ingredients`, { method: 'PUT', body }),
  planSnacks: (id, date) => request(`/plans/${id}/days/${date}/snacks`),
  analyzePlanSnack: (id, date, name) => request(`/plans/${id}/days/${date}/snacks/analyze`, { method: 'POST', body: { name } }),
  savePlanSnack: (id, date, body) => request(`/plans/${id}/days/${date}/snacks/custom`, { method: 'PUT', body }),
  replacePlanMeal: (id, date, slot, body) => request(`/plans/${id}/days/${date}/meals/${slot}`, { method: 'PUT', body }),
  generatePlan: (payload) => request('/plans/generate', { method: 'POST', body: payload }),
  generatePlanStatus: (jobId) => request(`/plans/generate/${jobId}`),
  activeCheckin: () => request('/plans/active/checkin'),
  previewCheckin: (payload) => request('/plans/checkins/preview', { method: 'POST', body: payload }),
  checkinHistory: (limit = 10) => request(`/plans/checkins/history?limit=${limit}`),
  simulateCheckinDue: () => request('/plans/checkins/current/simulate-due', { method: 'POST' }),
  submitCheckin: (id, payload) => request(`/plans/checkins/${id}/submit`, { method: 'POST', body: payload }),
  reopenCheckin: (id) => request(`/plans/checkins/${id}/reopen`, { method: 'POST' }),
  decideCheckin: (id, action) => request(`/plans/checkins/${id}/decision`, { method: 'POST', body: { action } }),
  planDayProgress: (planId, day) => request(`/plans/${planId}/days/${day}/progress`),
  savePlanDayProgress: (planId, day, checkedItems) => request(`/plans/${planId}/days/${day}/progress`, {
    method: 'PUT', body: { checked_items: checkedItems },
  }),
  completePlanDay: (planId, day, checkedItems) => request(`/plans/${planId}/days/${day}/complete`, {
    method: 'POST', body: { checked_items: checkedItems },
  }),
  resetPlanDay: (planId, day) => request(`/plans/${planId}/days/${day}/progress`, { method: 'DELETE' }),
  skipMeal: (id, date, slot, skipped) => request(`/plans/${id}/days/${date}/skipped`, { method: 'PUT', body: { slot, skipped } }),
  changeDuration: (payload) => request('/plans/programs/current/change-duration', { method: 'POST', body: payload }),
  durationRequests: () => request('/expert/duration-requests'),
  approveDuration: (id, note = '') => request(`/expert/duration-requests/${id}/approve`, { method: 'POST', body: { note } }),
  rejectDuration: (id, note) => request(`/expert/duration-requests/${id}/reject`, { method: 'POST', body: { note } }),
  goalRisk: (payload) => request('/plans/goal-risk', { method: 'POST', body: payload }),
  finishProgram: (payload) => request('/plans/programs/current/finish', { method: 'POST', body: payload }),
  source: (id) => request(`/sources/${encodeURIComponent(id)}`),
  currentProgramSummary: () => request('/plans/programs/current/summary'),
  extendProgram: (additionalMonths) => request('/plans/programs/current/extend', {
    method: 'POST', body: { additional_months: additionalMonths },
  }),
  notifications: (limit = 20) => request(`/notifications?limit=${limit}`),
  markNotificationRead: (id) => request(`/notifications/${id}/read`, { method: 'PUT' }),
  chat: (message, language = localStorage.getItem('nutri_language') || 'vi') => request('/chat/messages', { method: 'POST', body: { message, language } }),
  streamChat: async (message, { onToken, onDone, onError, language = localStorage.getItem('nutri_language') || 'vi' }) => {
    const token = localStorage.getItem('access_token');
    const headers = { 'Content-Type': 'application/json' };
    if (token) headers.Authorization = `Bearer ${token}`;

    try {
      const res = await fetch(`${BASE}/chat/stream`, {
        method: 'POST',
        headers,
        body: JSON.stringify({ message, language }),
      });

      if (!res.ok) {
        let detail;
        try { detail = (await res.json()).detail; } catch {}
        throw new ApiError(res.status, detail);
      }

      const reader = res.body.getReader();
      const decoder = new TextDecoder();
      let buffer = '';

      while (true) {
        const { value, done } = await reader.read();
        if (done) break;
        buffer += decoder.decode(value, { stream: true });

        const lines = buffer.split('\n');
        buffer = lines.pop();

        for (const line of lines) {
          if (line.startsWith('data: ')) {
            const dataStr = line.slice(6).trim();
            if (!dataStr) continue;
            try {
              const parsed = JSON.parse(dataStr);
              if (parsed.error) {
                onError?.(parsed.error);
                return;
              }
              if (parsed.token) {
                onToken?.(parsed.token);
              }
              if (parsed.done) {
                onDone?.(parsed.citations || [], parsed.warnings || [], parsed.message_id ?? null);
              }
            } catch (e) {
              console.error('Lỗi parse SSE token:', e);
            }
          }
        }
      }
    } catch (e) {
      onError?.(e.message || 'Không thể kết nối stream');
    }
  },
  chatHistory: () => request('/chat/messages'),
  clearChatHistory: () => request('/chat/messages', { method: 'DELETE' }),
  flagChatMessage: (messageId, payload) => request(`/chat/messages/${messageId}/flag`, {
    method: 'POST',
    body: payload,
  }),
  analyzeMeal: (file) => {
    const fd = new FormData();
    fd.append('file', file);
    return request('/vision/analyze-meal', { method: 'POST', body: fd, isForm: true });
  },
  logMeal: (payload) => request('/vision/log-meal', { method: 'POST', body: payload }),
  foodComposition: (q) => request(`/catalog/food-composition?q=${encodeURIComponent(q)}&limit=8`),
  register: (payload) => request('/auth/register', { method: 'POST', body: payload }),
  sendRegisterPin: (email) => request('/auth/send-pin', { method: 'POST', body: { email } }),
  verifyRegisterPin: (email, pin) => request('/auth/verify-pin', { method: 'POST', body: { email, pin } }),
  checkEmail: (email) => request('/auth/check-email', { method: 'POST', body: { email } }),
  login: (email, password) => request('/auth/login', { method: 'POST', body: { email, password } }),
  verifyEmail: (token) => request(`/auth/verify?token=${encodeURIComponent(token)}`),
  resendVerification: () => request('/auth/resend-verification', { method: 'POST' }),

  // dữ liệu cho dropdown/checkbox - lấy từ bảng medical_conditions, allergens
  conditions: () => request('/catalog/conditions'),
  allergens: () => request('/catalog/allergens'),
  foods: (q = '') => request(`/catalog/foods${q ? `?q=${encodeURIComponent(q)}` : ''}`),
  exercises: () => request('/catalog/exercises'),
  seedDemo: () => request('/demo/seed', { method: 'POST' }),
  // Admin
  adminUsers: (q = '') => request(`/admin/users${q ? `?q=${q}` : ''}`),
  createAdminUser: (payload) => request('/admin/users', { method: 'POST', body: payload }),
  updateUserRole: (id, role) => request(`/admin/users/${id}/role`, { method: 'PATCH', body: { role } }),
  deleteUser: (id) => request(`/admin/users/${id}`, { method: 'DELETE' }),
  bulkDeleteUsers: (userIds) => request('/admin/users/bulk-delete', { method: 'DELETE', body: { user_ids: userIds } }),
  auditLogs: (params = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== '' && value != null) query.set(key, value);
    });
    return request(`/admin/audit?${query.toString()}`);
  },
  // Danh mục tài liệu
  docCategories: () => request('/admin/doc-categories'),
  createDocCategory: (payload) => request('/admin/doc-categories', { method: 'POST', body: payload }),
  updateDocCategory: (id, payload) => request(`/admin/doc-categories/${id}`, { method: 'PATCH', body: payload }),
  deleteDocCategory: (id) => request(`/admin/doc-categories/${id}`, { method: 'DELETE' }),
  // Expert
  expertChatFlags: (status = 'PENDING') => request(`/expert/chat-flags?status=${encodeURIComponent(status)}`),
  reviewExpertChatFlag: (flagId, payload) => request(`/expert/chat-flags/${flagId}/expert`, { method: 'PATCH', body: payload }),
  resolveExpertChatFlag: (flagId, payload) => request(`/expert/chat-flags/${flagId}/resolve`, {
    method: 'PATCH',
    body: payload,
  }),
  expertMedicalReviews: (status = 'PENDING') => request(`/expert/medical-reviews?status=${encodeURIComponent(status)}`),
  expertMedicalReviewDetail: (id) => request(`/expert/medical-reviews/${id}`),
  expertDecideMedicalReview: (id, payload) => request(`/expert/medical-reviews/${id}/decide`, {
    method: 'PATCH',
    body: payload,
  }),
  expertPlanReviews: (status = 'PENDING_EXPERT_REVIEW') => request(`/expert/plan-reviews?status=${encodeURIComponent(status)}`),
  expertPlanReviewDetail: (id) => request(`/expert/plan-reviews/${id}`),
  expertUpdatePlanReview: (id, payload) => request(`/expert/plan-reviews/${id}`, {
    method: 'PUT',
    body: payload,
  }),
  expertPlanMealLookup: (id, name) => request(`/expert/plan-reviews/${id}/meal-lookup`, {
    method: 'POST',
    body: { name },
  }),
  expertApprovePlanReview: (id, payload = {}) => request(`/expert/plan-reviews/${id}/approve`, {
    method: 'POST',
    body: payload,
  }),
  expertRejectPlanReview: (id, payload) => request(`/expert/plan-reviews/${id}/reject`, {
    method: 'POST',
    body: payload,
  }),
  visionFeedbackQueue: () => request('/expert/vision-feedback'),
  reviewVisionFeedback: (id, payload) => request(`/expert/vision-feedback/${id}/review`, { method: 'PATCH', body: payload }),
  fewShotExamples: () => request('/expert/few-shot'),
  updateFewShot: (id, payload) => request(`/expert/few-shot/${id}`, { method: 'PATCH', body: payload }),
  pendingDocs: (status = "PENDING") => request(`/expert/documents/pending?status=${status}`),
  previewDoc: (id) => request(`/expert/documents/${id}/preview`),
  reviewDoc: (id, status, category_id = null, reason = null) => request(`/expert/documents/${id}/review`, {
    method: 'PATCH',
    body: { status, ...(category_id ? { category_id: Number(category_id) } : {}), ...(reason ? { reason } : {}) },
  }),
  updateDocCategoryAssignment: (id, category_id = null) => request(`/expert/documents/${id}/category`, {
    method: 'PATCH',
    body: { category_id: category_id ? Number(category_id) : null },
  }),
  resetDocs: () => request('/expert/documents/reset', { method: 'POST' }),
  uploadDoc: ({ title, source_name, source_url, category_id, raw_text, file, summary, cover_image_url, image_credit, as_draft }) => {
    const fd = new FormData();
    fd.append('title', title);
    fd.append('source_name', source_name);
    if (source_url) fd.append('source_url', source_url);
    if (category_id) fd.append('category_id', category_id);
    if (raw_text) fd.append('raw_text', raw_text);
    if (file) fd.append('file', file);
    if (summary) fd.append('summary', summary);
    if (cover_image_url) fd.append('cover_image_url', cover_image_url);
    if (image_credit) fd.append('image_credit', image_credit);
    if (as_draft) fd.append('as_draft', 'true');
    return request('/expert/documents/upload', { method: 'POST', body: fd, isForm: true });
  },
  // Chuyên gia sửa bản nháp / bài bị từ chối, rồi bấm Gửi duyệt để chuyển sang Admin
  translateFoodNames: (language, names) => request('/food-names/translate', { method: 'POST', body: { language, names } }),
  updateDoc: (id, payload) => request(`/expert/documents/${id}`, { method: 'PUT', body: payload }),
  submitDoc: (id) => request(`/expert/documents/${id}/submit`, { method: 'POST' }),
  // Tách chữ, tiêu đề mục, ảnh từ file PDF/Word/TXT/Markdown để soạn tiếp trước khi gửi duyệt
  extractDoc: (file) => {
    const fd = new FormData();
    fd.append('file', file);
    return request('/expert/documents/extract', { method: 'POST', body: fd, isForm: true });
  },
  uploadArticleImage: (file) => {
    const fd = new FormData();
    fd.append('file', file);
    return request('/expert/documents/images', { method: 'POST', body: fd, isForm: true });
  },
  // Kho bài viết
  articles: (params = {}) => {
    const query = new URLSearchParams();
    Object.entries(params).forEach(([key, value]) => {
      if (value !== '' && value != null) query.set(key, value);
    });
    return request(`/articles?${query.toString()}`);
  },
  articleDetail: (id) => request(`/articles/${id}`),
  articleCategories: () => request('/articles/categories'),
  article: (id) => request(`/articles/${id}`),
  articleTranslation: (id, language, part = 'preview') => request(`/articles/${encodeURIComponent(id)}/translation?${new URLSearchParams({language, part})}`),
  pendingTitleTranslation: (id, language) => request(`/expert/documents/${encodeURIComponent(id)}/title-translation?${new URLSearchParams({language})}`),
  me: () => request('/auth/me'),
  updateProfile: (payload) => request('/auth/me', { method: 'PUT', body: payload }),
  consents: () => request('/auth/consents'),
  updateConsent: (consent_type, granted, source = 'PROFILE') => request('/auth/consents', {
    method: 'PUT',
    body: { consent_type, granted, source },
  }),
  medicalStatus: () => request('/plans/medical-status'),
  submitMedicalReview: (user_submitted = {}) => request('/plans/medical-reviews', {
    method: 'POST',
    body: { user_submitted },
  }),
  resubmitMedicalReview: (user_submitted = {}) => request('/plans/medical-reviews/resubmit', {
    method: 'POST',
    body: { user_submitted },
  }),
  medicalResume: () => request('/plans/medical-resume', { method: 'POST' }),



  // Activity từ Mobile (bước chân, calo tiêu hao)
  todayActivity: () => request('/tracking/today-activity'),
  syncActivity: (payload) => request('/tracking/daily-activity', { method: 'POST', body: payload }),

  // Nhật ký thủ công - bữa ăn, vận động, cân nặng
  meals: (d) => request(`/tracking/meals${d ? `?d=${d}` : ''}`),
  addMeal: (payload) => request('/tracking/meals', { method: 'POST', body: payload }),
  ingredientNames: () => request('/tracking/ingredients'),
  updateMealIngredients: (id, components) => request(`/tracking/meals/${id}/ingredients`, { method: 'PATCH', body: { components } }),
  deleteMeal: (id) => request(`/tracking/meals/${id}`, { method: 'DELETE' }),
  activities: (d) => request(`/tracking/activities${d ? `?d=${d}` : ''}`),
  addActivity: (payload) => request('/tracking/activities', { method: 'POST', body: payload }),
  deleteActivity: (id) => request(`/tracking/activities/${id}`, { method: 'DELETE' }),
  weightHistory: (days = 90) => request(`/tracking/weight?days=${days}`),
  updateWeight: (payload) => request('/tracking/weight', { method: 'PUT', body: payload }),
};
