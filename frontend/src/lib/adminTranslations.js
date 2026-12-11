import { usePageTranslation } from './pageTranslations.js';

const dictionary = {
  "Luyện tập": ["Training", "训练"],
  "Ảnh đại diện mới": ["New photo", "新头像"],
  "Trong Cài đặt": ["In Settings", "设置页"],
  "Trên thanh đầu trang": ["In the top bar", "顶部栏"],
  "Cài đặt": ["Settings", "设置"],
  "Quyền riêng tư": ["Privacy", "隐私"],
  "Hồ sơ sức khỏe": ["Health profile", "健康档案"],
  "Điền đủ mục Hồ sơ sức khỏe thì mới lưu được thay đổi.": ["Complete the Health profile section before saving.", "请先填写完整健康档案再保存。"],
  "Ảnh đại diện": ["Profile photo", "头像"],
  "Chỉnh ảnh đại diện": ["Adjust photo", "调整头像"],
  "Xác nhận đổi ảnh": ["Confirm new photo", "确认更换"],
  "Kéo ảnh để chọn vị trí, dùng thanh trượt để phóng to.": ["Drag the photo to position it and use the slider to zoom.", "拖动图片调整位置，用滑块缩放。"],
  "Phóng to": ["Zoom", "缩放"],
  "Xác nhận gỡ": ["Confirm removal", "确认移除"],
  "Bạn có chắc muốn gỡ ảnh đại diện không?": ["Remove your profile photo?", "确定要移除头像吗？"],
  "Về Tổng quan": ["Back to overview", "返回总览"],
  "Hồ sơ cá nhân": ["My profile", "个人资料"],
  "Đổi ảnh đại diện": ["Change photo", "更换头像"],
  "Gỡ ảnh đại diện": ["Remove photo", "移除头像"],
  "Đăng xuất": ["Sign out", "退出登录"],
  "Không đổi được ảnh đại diện.": ["Could not change the photo.", "无法更换头像。"],
  "Không đọc được ảnh này. Hãy chọn ảnh JPG, PNG hoặc WEBP.": ["This image cannot be read. Choose a JPG, PNG or WEBP file.", "无法读取该图片，请选择 JPG、PNG 或 WEBP。"],
  "Cần xử lý": ["To do", "待处理"],
  "Đã xong": ["Done", "已完成"],
  "Cần duyệt": ["To approve", "待审批"],
  "Chờ chuyên gia": ["With expert", "等待专家"],
  "Câu trả lời đính chính": ["Corrected answer", "更正后的回答"],
  "Nguồn tham khảo (bắt buộc)": ["References (required)", "参考来源（必填）"],
  "Lưu vào Kho tài liệu sau khi duyệt": ["Save to the document library once approved", "审批后存入资料库"],
  "Câu hỏi trong kho (bỏ thông tin cá nhân)": ["Library question (remove personal details)", "资料库问题（删除个人信息）"],
  "Lý do trả lại": ["Reason for returning", "退回原因"],
  "Xác nhận trả lại": ["Confirm return", "确认退回"],
  "Mới": ["New", "新"],
  "Đang soạn": ["Drafting", "编辑中"],
  "Bị trả lại": ["Returned", "已退回"],
  "Ưu tiên cao": ["High priority", "高优先级"],
  "Admin trả lại:": ["Returned by Admin:", "管理员退回："],
  "Hội thoại gốc": ["Original conversation", "原始对话"],
  "Câu hỏi của người dùng": ["User's question", "用户的问题"],
  "Câu trả lời đầy đủ của AI": ["Full AI answer", "AI完整回答"],
  "Xem hội thoại gốc": ["View original conversation", "查看原始对话"],
  "Bài viết & tài liệu": ["Articles & documents", "文章与资料"],
  "Đính chính AI": ["AI corrections", "AI更正"],
  "Tìm theo câu hỏi hoặc nội dung đính chính": ["Search question or correction", "按问题或更正内容搜索"],
  "Mở để duyệt": ["Open to review", "打开审核"],
  "Sửa và gửi lại": ["Edit and resubmit", "修改后重新提交"],
  "Duyệt cuối đính chính do Chuyên gia gửi, hoặc trả lại kèm lý do.": ["Give final approval to expert corrections, or return them with a reason.", "对专家提交的更正进行终审，或注明原因退回。"],
  "Xem từng báo cáo, từ chối nếu AI trả lời đúng, hoặc sửa lại và gửi Admin duyệt.": ["Review each report: reject it if the AI was right, or correct the answer and send it to Admin.", "逐条查看举报：若AI回答正确则拒绝，否则更正后提交管理员审核。"],
  "Tìm theo câu hỏi": ["Search by question", "按问题搜索"],
  "Chọn hướng xử lý": ["Choose how to handle it", "选择处理方式"],
  "Từ chối báo cáo": ["Reject report", "拒绝举报"],
  "AI trả lời đúng. Kết thúc tại đây.": ["The AI was right. This closes the report.", "AI回答正确，处理到此结束。"],
  "Sửa lại câu trả lời": ["Correct the answer", "更正回答"],
  "Soạn đính chính rồi gửi Admin duyệt.": ["Write a correction and send it to Admin.", "撰写更正并提交管理员审核。"],
  "Câu trả lời đính chính (người dùng sẽ đọc)": ["Correction (the user will read this)", "更正内容（用户可见）"],
  "Nguồn tham khảo (bắt buộc, chọn từ Kho tài liệu)": ["Sources (required, from the library)", "参考来源（必填，从资料库选择）"],
  "Bỏ nguồn": ["Remove source", "移除来源"],
  "Thêm nguồn": ["Add source", "添加来源"],
  "+ Thêm nguồn": ["+ Add source", "+ 添加来源"],
  "Đề xuất đưa vào Kho tài liệu sau khi được duyệt": ["Add to the document library once approved", "通过审核后加入资料库"],
  "Xem như người dùng": ["Preview as user", "以用户视角预览"],
  "Câu hỏi lưu kho:": ["Library question:", "入库问题："],
  "Đã từ chối báo cáo.": ["Report rejected.", "举报已拒绝。"],
  "Đang chờ Chuyên gia xử lý.": ["Waiting for an expert.", "等待专家处理。"],
  "Lý do trả lại (bắt buộc khi trả lại)": ["Reason (required to return)", "退回原因（退回时必填）"],
  "Trả lại chuyên gia": ["Return to expert", "退回给专家"],
  "Duyệt và gửi người dùng": ["Approve and send to user", "通过并发送给用户"],
  "Từ chối báo cáo này?": ["Reject this report?", "拒绝此举报？"],
  "Xác nhận từ chối": ["Confirm rejection", "确认拒绝"],
  "Báo cáo được đóng, không chuyển sang Admin, câu trả lời gốc vẫn hiển thị.": ["The report is closed without Admin review and the original answer stays visible.", "举报关闭，不转交管理员，原回答继续显示。"],
  "Lý do (bắt buộc, người dùng sẽ thấy)": ["Reason (required, shown to the user)", "原因（必填，用户可见）"],
  "Vui lòng chọn ít nhất một nguồn trong Kho tài liệu.": ["Choose at least one source from the library.", "请从资料库至少选择一个来源。"],
  "Đã gửi đính chính cho Admin duyệt.": ["Correction sent to Admin.", "更正已提交管理员审核。"],
  "Đã từ chối báo cáo. Câu trả lời AI được giữ nguyên.": ["Report rejected. The AI answer is unchanged.", "举报已拒绝，AI回答保持不变。"],
  "Vui lòng nhập lý do trả lại.": ["Enter a reason for returning it.", "请输入退回原因。"],
  "Đã duyệt và gửi đính chính tới người dùng.": ["Approved and sent to the user.", "已通过并发送给用户。"],
  "Đã trả lại cho Chuyên gia.": ["Returned to the expert.", "已退回给专家。"],
  "Đã lưu nháp đính chính.": ["Correction draft saved.", "更正草稿已保存。"],
  "Tạo tài liệu": ["Create document", "创建资料"],
  "Kho tài liệu": ["Document library", "资料库"],
  "Tìm, lọc, xem trước, sửa và gửi duyệt các tài liệu đã tạo.": ["Search, filter, preview, edit and submit your documents.", "搜索、筛选、预览、修改并提交您创建的资料。"],
  "Tìm theo tên tài liệu": ["Search by document title", "按资料标题搜索"],
  "Nháp": ["Draft", "草稿"],
  "Số tài liệu:": ["Documents:", "资料数："],
  "Chọn tài liệu": ["Select document", "选择资料"],
  "Tác giả:": ["Author:", "作者："],
  "Số ký tự:": ["Characters:", "字符数："],
  "Ngày tạo:": ["Created:", "创建日期："],
  "Chưa rõ": ["Unknown", "未知"],
  "Xem trước": ["Preview", "预览"],
  "Soạn hoặc tải tài liệu có nguồn rõ ràng, kiểm tra lại rồi bấm Gửi duyệt. Admin là người duyệt cuối.": ["Write or upload documents with clear sources, check them, then press Send for review. Admin gives the final approval.", "撰写或上传来源明确的资料，检查后点击“提交审核”。由管理员做最终审批。"],
  "Đã lưu nháp \"{0}\". Kiểm tra lại rồi bấm Gửi duyệt.": ["Draft \"{0}\" saved. Check it, then press Send for review.", "草稿“{0}”已保存。检查后请点击“提交审核”。"],
  "Đang sửa bài \"{0}\"": ["Editing \"{0}\"", "正在编辑“{0}”"],
  "Hủy sửa": ["Cancel editing", "取消编辑"],
  "Lý do từ chối:": ["Rejection reason:", "拒绝原因："],
  "Lưu nháp": ["Save draft", "保存草稿"],
  "Không thể gửi duyệt: {0}": ["Could not send for review: {0}", "无法提交审核：{0}"],
  "Trạng thái tài liệu": ["Document status", "资料状态"],
  "Bản nháp": ["Drafts", "草稿"],
  "Bản nháp:": ["Drafts:", "草稿："],
  "Chờ Admin duyệt": ["Awaiting Admin review", "等待管理员审核"],
  "Đã từ chối": ["Rejected", "已拒绝"],
  "Không có tài liệu nào trong mục này.": ["No documents in this list.", "此列表中没有资料。"],
  "Bài viết chờ duyệt": ["Articles awaiting review", "待审核文章"],
  "AI bị báo cáo": ["Flagged AI responses", "被举报的AI回答"],
  "Menu": ["Menu", "菜单"],
  "Tạo mới": [
    "Create",
    "新建"
  ],
  "Cập nhật": [
    "Update",
    "更新"
  ],
  "Xóa": [
    "Delete",
    "删除"
  ],
  "Phê duyệt": [
    "Approve",
    "批准"
  ],
  "Tài khoản": [
    "Account",
    "账户"
  ],
  "Danh mục": [
    "Categories",
    "分类"
  ],
  "Tài liệu": [
    "Documents",
    "文档"
  ],
  "Tin nhắn": [
    "Messages",
    "消息"
  ],
  "Họ và tên": [
    "Full name",
    "姓名"
  ],
  "Vai trò": [
    "Role",
    "角色"
  ],
  "Tên": [
    "Name",
    "名称"
  ],
  "Đường dẫn": [
    "Slug",
    "路径"
  ],
  "Danh mục cha": [
    "Parent category",
    "父分类"
  ],
  "Không có dữ liệu.": [
    "No data.",
    "暂无数据。"
  ],
  "Khoảng ngày không hợp lệ. Hãy chọn từ {0} đến {1}, và Từ ngày không được sau Đến ngày.": [
    "Invalid date range. Choose between {0} and {1}; the start date must not be after the end date.",
    "日期范围无效。请选择 {0} 至 {1}，开始日期不得晚于结束日期。"
  ],
  "Không tải được nhật ký hệ thống.": [
    "Unable to load audit logs.",
    "无法加载系统日志。"
  ],
  "Nhật ký hệ thống": [
    "Audit log",
    "系统日志"
  ],
  "Theo dõi các thao tác quản trị quan trọng. Mật khẩu và token không được hiển thị.": [
    "Track important administrative actions. Passwords and tokens are not displayed.",
    "跟踪重要的管理操作。密码和令牌不会显示。"
  ],
  "Tên, email hoặc ID…": [
    "Name, email or ID…",
    "姓名、邮箱或 ID…"
  ],
  "Mọi hành động": [
    "All actions",
    "所有操作"
  ],
  "Mọi đối tượng": [
    "All entities",
    "所有对象"
  ],
  "Từ ngày": [
    "From date",
    "开始日期"
  ],
  "Đến ngày": [
    "To date",
    "结束日期"
  ],
  "Đang chọn": [
    "Selected",
    "已选择"
  ],
  "bộ lọc": [
    "filters",
    "个筛选条件"
  ],
  "Xóa bộ lọc": [
    "Clear filters",
    "清除筛选"
  ],
  "Đang lọc…": [
    "Filtering…",
    "筛选中…"
  ],
  "Áp dụng bộ lọc": [
    "Apply filters",
    "应用筛选"
  ],
  "Thời gian": [
    "Time",
    "时间"
  ],
  "Người thực hiện": [
    "Actor",
    "操作人"
  ],
  "Hành động": [
    "Action",
    "操作"
  ],
  "Đối tượng": [
    "Entity",
    "对象"
  ],
  "Mô tả": [
    "Description",
    "描述"
  ],
  "Chưa có bản ghi phù hợp.": [
    "No matching records.",
    "没有符合条件的记录。"
  ],
  "Hệ thống": [
    "System",
    "系统"
  ],
  "Chi tiết": [
    "Details",
    "详情"
  ],
  "bản ghi · Trang": [
    "records · Page",
    "条记录 · 页"
  ],
  "Trang trước": [
    "Previous",
    "上一页"
  ],
  "Trang sau": [
    "Next",
    "下一页"
  ],
  "Chi tiết thao tác": [
    "Action details",
    "操作详情"
  ],
  "Đóng": [
    "Close",
    "关闭"
  ],
  "ID kỹ thuật": [
    "Technical ID",
    "技术 ID"
  ],
  "Địa chỉ IP": [
    "IP address",
    "IP 地址"
  ],
  "Chưa ghi nhận": [
    "Not recorded",
    "未记录"
  ],
  "Dữ liệu trước thay đổi": [
    "Data before change",
    "更改前数据"
  ],
  "Dữ liệu sau thay đổi": [
    "Data after change",
    "更改后数据"
  ],
  "Danh mục tài liệu": [
    "Document categories",
    "文档分类"
  ],
  "Dùng để phân loại tài liệu tri thức trước khi đưa vào RAG.": [
    "Organize knowledge documents before adding them to RAG.",
    "用于在纳入 RAG 前对知识文档进行分类。"
  ],
  "Số tài liệu": [
    "Documents",
    "文档数量"
  ],
  "Đã thêm \"{0}\".": [
    "Added “{0}”.",
    "已添加“{0}”。"
  ],
  "Không thêm được: {0}": [
    "Unable to add: {0}",
    "无法添加：{0}"
  ],
  "Đã cập nhật tên danh mục.": [
    "Category name updated.",
    "分类名称已更新。"
  ],
  "Không sửa được: {0}": [
    "Unable to edit: {0}",
    "无法编辑：{0}"
  ],
  "Đã xóa \"{0}\".": [
    "Deleted “{0}”.",
    "已删除“{0}”。"
  ],
  "Không xóa được: {0}": [
    "Unable to delete: {0}",
    "无法删除：{0}"
  ],
  "Tên {0} mới": [
    "New category name",
    "新分类名称"
  ],
  "Tên danh mục từ 2-100 ký tự và phải chứa chữ cái.": [
    "Category names must contain 2–100 characters, including letters.",
    "分类名称须为 2–100 个字符，且包含字母。"
  ],
  "Thêm": [
    "Add",
    "添加"
  ],
  "Đường dẫn (tự động)": [
    "Slug (automatic)",
    "路径（自动生成）"
  ],
  "Chưa có danh mục nào.": [
    "No categories yet.",
    "暂无分类。"
  ],
  "Lưu": [
    "Save",
    "保存"
  ],
  "Hủy": [
    "Cancel",
    "取消"
  ],
  "Xem {0} bài viết trong danh mục {1}": [
    "View {0} articles in {1}",
    "查看 {1} 中的 {0} 篇文章"
  ],
  "bài viết →": [
    "articles →",
    "篇文章 →"
  ],
  "Sửa": [
    "Edit",
    "编辑"
  ],
  "Xóa danh mục?": [
    "Delete category?",
    "删除分类？"
  ],
  "Hủy bỏ": [
    "Cancel",
    "取消"
  ],
  "Đang xóa…": [
    "Deleting…",
    "删除中…"
  ],
  "sẽ bị xóa.": [
    "will be deleted.",
    "将被删除。"
  ],
  "mục đang thuộc danh mục này": [
    "items in this category",
    "个属于该分类的项目"
  ],
  "vẫn được giữ nguyên": [
    "will be retained",
    "将保留"
  ],
  ", chỉ bị bỏ trống phần phân loại.": [
    ", only their category will be cleared.",
    "，仅清除分类。"
  ],
  "Danh mục này chưa có mục nào bên trong.": [
    "This category has no items.",
    "此分类暂无项目。"
  ],
  "Không tìm thấy người dùng nào khớp \"{0}\".": [
    "No users match “{0}”.",
    "没有与“{0}”匹配的用户。"
  ],
  "Đã đổi vai trò thành {0}.": [
    "Role changed to {0}.",
    "角色已更改为 {0}。"
  ],
  "Không đổi được vai trò: {0}": [
    "Unable to change role: {0}",
    "无法更改角色：{0}"
  ],
  "Đã xóa tài khoản {0}.": [
    "Deleted account {0}.",
    "已删除账户 {0}。"
  ],
  "Đã xóa {0} tài khoản.": [
    "Deleted {0} accounts.",
    "已删除 {0} 个账户。"
  ],
  "Đã tạo tài khoản {0}@gmail.com.": [
    "Created account {0}@gmail.com.",
    "已创建账户 {0}@gmail.com。"
  ],
  "Không tạo được tài khoản: {0}": [
    "Unable to create account: {0}",
    "无法创建账户：{0}"
  ],
  "Quản lý người dùng": [
    "User management",
    "用户管理"
  ],
  "Tạo người dùng": [
    "Create user",
    "创建用户"
  ],
  "Tìm theo tên hoặc email…": [
    "Search by name or email…",
    "按姓名或邮箱搜索…"
  ],
  "Tìm": [
    "Search",
    "搜索"
  ],
  "Xóa đã chọn (": [
    "Delete selected (",
    "删除所选（"
  ],
  "Chọn tất cả người dùng đang hiển thị": [
    "Select all displayed users",
    "选择所有显示的用户"
  ],
  "Họ tên": [
    "Full name",
    "姓名"
  ],
  "Không tìm thấy người dùng nào.": [
    "No users found.",
    "未找到用户。"
  ],
  "Chọn tài khoản {0}": [
    "Select account {0}",
    "选择账户 {0}"
  ],
  "Không thể tự xóa tài khoản đang đăng nhập": [
    "You cannot delete your own account",
    "无法删除当前登录的账户"
  ],
  "Không thể tự thay đổi vai trò của tài khoản đang đăng nhập": [
    "You cannot change your own role",
    "无法更改当前登录账户的角色"
  ],
  "Xóa người dùng?": [
    "Delete user?",
    "删除用户？"
  ],
  "Xóa vĩnh viễn": [
    "Delete permanently",
    "永久删除"
  ],
  "sẽ bị xóa vĩnh viễn cùng toàn bộ hồ sơ sức khỏe. Hành động này không hoàn tác được.": [
    "will be permanently deleted with all health records. This cannot be undone.",
    "及其所有健康档案将被永久删除。此操作无法撤销。"
  ],
  "Xóa {0} người dùng?": [
    "Delete {0} users?",
    "删除 {0} 个用户？"
  ],
  "Xóa vĩnh viễn {0} tài khoản": [
    "Permanently delete {0} accounts",
    "永久删除 {0} 个账户"
  ],
  "Toàn bộ hồ sơ sức khỏe và dữ liệu liên quan của các tài khoản đã chọn sẽ bị xóa vĩnh viễn. Hành động này không hoàn tác được.": [
    "All health records and related data for the selected accounts will be permanently deleted. This cannot be undone.",
    "所选账户的所有健康档案及相关数据将被永久删除。此操作无法撤销。"
  ],
  "Đang tạo…": [
    "Creating…",
    "创建中…"
  ],
  "Tạo tài khoản": [
    "Create account",
    "创建账户"
  ],
  "Nguyễn Văn An": [
    "Example name",
    "示例姓名"
  ],
  "Nhập 2-100 ký tự; không dùng emoji hoặc ký tự đặc biệt.": [
    "Enter 2–100 characters; no emoji or special characters.",
    "输入 2–100 个字符；请勿使用表情符号或特殊字符。"
  ],
  "Chỉ nhập phần tên Gmail bằng chữ, số, dấu chấm hoặc gạch dưới.": [
    "Enter only the Gmail username using letters, digits, dots or underscores.",
    "仅输入 Gmail 用户名，可使用字母、数字、点或下划线。"
  ],
  "Mật khẩu": [
    "Password",
    "密码"
  ],
  "Mật khẩu phải có ít nhất 8 ký tự.": [
    "Password must contain at least 8 characters.",
    "密码至少需要 8 个字符。"
  ],
  "Xác nhận mật khẩu": [
    "Confirm password",
    "确认密码"
  ],
  "Mật khẩu xác nhận không khớp.": [
    "Passwords do not match.",
    "两次输入的密码不一致。"
  ],
  "Tôi xác nhận tài khoản này sẽ có toàn quyền quản trị hệ thống.": [
    "I confirm this account will have full administrative access.",
    "我确认此账户将拥有完整的系统管理权限。"
  ],
  "Chờ xử lý (PENDING)": [
    "Pending (PENDING)",
    "待处理（PENDING）"
  ],
  "Đã đính chính (RESOLVED)": [
    "Corrected (RESOLVED)",
    "已更正（RESOLVED）"
  ],
  "Đã bỏ qua (DISMISSED)": [
    "Dismissed (DISMISSED)",
    "已忽略（DISMISSED）"
  ],
  "Thông tin chưa chính xác": [
    "Inaccurate information",
    "信息不准确"
  ],
  "Chưa phù hợp bệnh nền / dị ứng": [
    "Unsuitable for medical conditions or allergies",
    "不适合基础疾病或过敏情况"
  ],
  "Thiếu nguồn trích dẫn tin cậy": [
    "Missing reliable citations",
    "缺少可靠引用"
  ],
  "Lý do khác": [
    "Other reason",
    "其他原因"
  ],
  "Giảm cân": [
    "Lose weight",
    "减重"
  ],
  "Tăng cân": [
    "Gain weight",
    "增重"
  ],
  "Duy trì": [
    "Maintain",
    "维持"
  ],
  "Tăng cơ": [
    "Build muscle",
    "增肌"
  ],
  "Chế độ bệnh lý": [
    "Medical diet",
    "疾病饮食管理"
  ],
  "Không tải được danh sách phản hồi AI.": [
    "Unable to load AI response reports.",
    "无法加载 AI 回复报告列表。"
  ],
  "Vui lòng nhập câu trả lời đính chính chuyên môn trước khi gửi.": [
    "Enter a professional correction before submitting.",
    "提交前请输入专业更正回复。"
  ],
  "Vui lòng nhập câu hỏi tổng quát phi định danh để lưu vào kho tri thức RAG.": [
    "Enter a general de-identified question to store in RAG.",
    "请输入去标识化的通用问题以保存到 RAG 知识库。"
  ],
  "Đã bỏ qua báo cáo này (AI trả lời đúng).": [
    "Report dismissed (AI response was correct).",
    "已忽略该报告（AI 回复正确）。"
  ],
  "Đã gửi đính chính tới người dùng.": [
    "Correction sent to the user.",
    "已向用户发送更正。"
  ],
  "Đã gửi đính chính tới người dùng và lưu vào kho tri thức RAG.": [
    "Correction sent to the user and saved to RAG.",
    "已向用户发送更正并保存至 RAG。"
  ],
  "Đã gửi đính chính tới người dùng, nhưng chưa lập được chỉ mục RAG nên AI chưa dùng được nội dung này. Hãy báo quản trị viên kiểm tra dịch vụ embedding (Ollama) và lập chỉ mục lại tài liệu.": [
    "Correction sent, but RAG indexing failed. Ask an administrator to check the embedding service (Ollama) and reindex the document.",
    "更正已发送，但 RAG 索引失败。请联系管理员检查嵌入服务（Ollama）并重新索引文档。"
  ],
  "Không thể xử lý báo cáo.": [
    "Unable to process the report.",
    "无法处理报告。"
  ],
  "Duyệt phản hồi AI": [
    "Review AI responses",
    "审核 AI 回复"
  ],
  "Kiểm duyệt các câu trả lời AI bị người dùng báo cáo, gửi đính chính chuyên môn và bổ sung tri thức vào RAG.": [
    "Review reported AI answers, send expert corrections and add knowledge to RAG.",
    "审核用户举报的 AI 回复，发送专业更正并补充 RAG 知识。"
  ],
  "Đang tải danh sách phản hồi AI…": [
    "Loading AI response reports…",
    "正在加载 AI 回复报告…"
  ],
  "Không có báo cáo nào ở trạng thái này.": [
    "No reports in this status.",
    "此状态下暂无报告。"
  ],
  "Hồ sơ ẩn danh:": [
    "De-identified profile:",
    "去标识化档案："
  ],
  "Mục tiêu:": [
    "Goal:",
    "目标："
  ],
  "Bệnh nền:": [
    "Medical conditions:",
    "基础疾病："
  ],
  "Không có bệnh nền": [
    "No medical conditions",
    "无基础疾病"
  ],
  "Dị ứng:": [
    "Allergies:",
    "过敏："
  ],
  "Câu hỏi người dùng": [
    "User question",
    "用户问题"
  ],
  "(Không có câu hỏi liền trước)": [
    "(No preceding question)",
    "（无前序问题）"
  ],
  "Ghi chú báo cáo:": [
    "Report note:",
    "举报备注："
  ],
  "Câu trả lời AI bị báo cáo": [
    "Reported AI answer",
    "被举报的 AI 回复"
  ],
  "Câu trả lời đính chính của chuyên gia": [
    "Expert correction",
    "专家更正回复"
  ],
  "Nhập câu trả lời chuẩn chuyên môn để hiển thị cho người dùng…": [
    "Enter a professional answer to show the user…",
    "请输入向用户展示的专业回复…"
  ],
  "Lưu cặp Hỏi–Đáp này vào kho tri thức RAG cho AI học": [
    "Save this Q&A to the RAG knowledge base",
    "将此问答保存至 RAG 知识库"
  ],
  "Câu hỏi tổng quát để lưu RAG (không chứa thông tin cá nhân)": [
    "General question for RAG (no personal information)",
    "用于 RAG 的通用问题（不含个人信息）"
  ],
  "VD: Người bị tiểu đường và dị ứng đậu phộng có nên dùng bơ đậu phộng không?": [
    "Example: Is peanut butter suitable for someone with diabetes and a peanut allergy?",
    "例如：糖尿病且对花生过敏的人适合食用花生酱吗？"
  ],
  "Câu trả lời đính chính ở trên cũng được lưu vào RAG: hãy viết ở dạng chung, không nhắc tới riêng người hỏi.": [
    "The correction will also be saved to RAG. Write it in general terms without identifying the questioner.",
    "上述更正也将保存至 RAG，请使用通用表述，不要提及具体提问者。"
  ],
  "Bỏ qua (AI trả lời đúng)": [
    "Dismiss (AI answer is correct)",
    "忽略（AI 回复正确）"
  ],
  "Đang xử lý…": [
    "Processing…",
    "处理中…"
  ],
  "Gửi đính chính": [
    "Send correction",
    "发送更正"
  ],
  "Đính chính của chuyên gia:": [
    "Expert correction:",
    "专家更正："
  ],
  "Đã bỏ qua báo cáo.": [
    "Report dismissed.",
    "报告已忽略。"
  ],
  " Ghi chú: {0}": [
    " Note: {0}",
    " 备注：{0}"
  ],
  "tài liệu": [
    "documents",
    "份文档"
  ],
  "Đã duyệt \"{0}\". Bài đã có trong Kho bài viết; Trợ lý AI dùng được sau khi hệ thống tạo xong vector RAG (có thể mất vài phút).": [
    "Approved “{0}”. It is in the article library; the AI can use it after RAG indexing completes.",
    "已批准“{0}”。文章已进入文章库；RAG 索引完成后 AI 即可使用。"
  ],
  "Đã từ chối \"{0}\".": [
    "Rejected “{0}”.",
    "已拒绝“{0}”。"
  ],
  "Không thể xử lý: {0}": [
    "Unable to process: {0}",
    "无法处理：{0}"
  ],
  "Đã {0} thành công {1} tài liệu!": [
    "Successfully {0} {1} documents!",
    "已成功{0} {1} 份文档！"
  ],
  "duyệt": [
    "approved",
    "批准"
  ],
  "từ chối": [
    "rejected",
    "拒绝"
  ],
  "Lỗi thao tác hàng loạt: {0}": [
    "Bulk action failed: {0}",
    "批量操作失败：{0}"
  ],
  "Không thể tải xem trước: {0}": [
    "Unable to load preview: {0}",
    "无法加载预览：{0}"
  ],
  "Không thể reset: {0}": [
    "Unable to reset: {0}",
    "无法重置：{0}"
  ],
  "Duyệt & Biên tập tài liệu dinh dưỡng": [
    "Nutrition document review & editing",
    "营养文档审核与编辑"
  ],
  "Đăng bài từ file PDF, Word, TXT, Markdown hoặc tự viết bài, xem trước như người đọc, rồi duyệt vào Kho bài viết & RAG.": [
    "Upload PDF, Word, TXT or Markdown files, or write articles, preview them and approve them for the article library and RAG.",
    "上传 PDF、Word、TXT、Markdown 或自行撰写文章，预览后审核至文章库和 RAG。"
  ],
  "Reset danh sách để Demo": [
    "Reset list for demo",
    "重置演示列表"
  ],
  "Tự viết bài": [
    "Write an article",
    "撰写文章"
  ],
  "Tải file PDF / Word / TXT / MD": [
    "Upload PDF / Word / TXT / MD",
    "上传 PDF / Word / TXT / MD"
  ],
  "Bỏ chọn tất cả": [
    "Deselect all",
    "取消全选"
  ],
  "Chọn tất cả": [
    "Select all",
    "全选"
  ],
  "Đang chờ duyệt:": [
    "Pending review:",
    "待审核："
  ],
  "bài": [
    "articles",
    "篇"
  ],
  " (Đã chọn {0})": [
    " ({0} selected)",
    "（已选 {0} 篇）"
  ],
  "Duyệt chọn (": [
    "Approve selected (",
    "批准所选（"
  ],
  "{0} tài liệu đã chọn": [
    "{0} documents selected",
    "已选 {0} 份文档"
  ],
  "Từ chối chọn (": [
    "Reject selected (",
    "拒绝所选（"
  ],
  "Không có tài liệu nào đang chờ duyệt. Hãy tải file PDF, Word, TXT, Markdown hoặc tự viết bài ở trên để thêm bài viết mới.": [
    "No documents pending review. Upload a PDF, Word, TXT or Markdown file, or write a new article above.",
    "暂无待审核文档。请在上方上传 PDF、Word、TXT、Markdown 或撰写新文章。"
  ],
  "Nguồn web": [
    "Web source",
    "网页来源"
  ],
  "xem nguồn gốc": [
    "view original source",
    "查看原始来源"
  ],
  "k ký tự": [
    "k characters",
    "千字符"
  ],
  "Danh mục:": [
    "Category:",
    "分类："
  ],
  "- Chưa phân loại -": [
    "- Uncategorized -",
    "- 未分类 -"
  ],
  "Xem trước & Chunks": [
    "Preview & chunks",
    "预览与分块"
  ],
  "Duyệt": [
    "Approve",
    "批准"
  ],
  "Từ chối": [
    "Reject",
    "拒绝"
  ],
  "Xem trước: {0}": [
    "Preview: {0}",
    "预览：{0}"
  ],
  "Duyệt vào RAG Index": [
    "Approve for RAG index",
    "批准加入 RAG 索引"
  ],
  "Nguồn:": [
    "Source:",
    "来源："
  ],
  "Không rõ": [
    "Unknown",
    "未知"
  ],
  "Văn bản bóc tách thô (Raw Text):": [
    "Extracted raw text:",
    "提取的原始文本："
  ],
  "Phân đoạn Ngữ nghĩa RAG (": [
    "RAG semantic chunks (",
    "RAG 语义分块（"
  ],
  "từ (tokens)": [
    "words (tokens)",
    "词（tokens）"
  ],
  "Xóa vĩnh viễn toàn bộ tài liệu?": [
    "Permanently delete all documents?",
    "永久删除所有文档？"
  ],
  "Thao tác này không hoàn tác được.": [
    "This action cannot be undone.",
    "此操作无法撤销。"
  ],
  "Toàn bộ tài liệu sẽ bị xóa, gồm cả bài đã duyệt đang hiện trong Kho bài viết, bài chờ duyệt, bài đã từ chối và mọi đoạn vector RAG. Trợ lý AI sẽ không còn tri thức để trích dẫn cho tới khi bạn đăng và duyệt lại bài viết.": [
    "All documents will be deleted, including approved, pending and rejected articles and all RAG vectors. The AI will have no knowledge to cite until articles are uploaded and approved again.",
    "所有文档均将删除，包括已批准、待审核、已拒绝文章和所有 RAG 向量。重新上传并审核文章前，AI 将无相关知识可引用。"
  ],
  "Lịch sử chat của người dùng và kho few-shot được giữ nguyên.": [
    "User chat history and the few-shot library will be preserved.",
    "用户聊天记录和 few-shot 库将保留。"
  ],
  "Từ chối tài liệu?": [
    "Reject document?",
    "拒绝文档？"
  ],
  "Quay lại": [
    "Back",
    "返回"
  ],
  "sẽ không được đưa vào Kho bài viết và RAG. Trang này chưa có mục xem lại bài đã từ chối.": [
    "will not be added to the article library or RAG. This page does not yet show rejected articles.",
    "不会加入文章库或 RAG。此页面暂不显示已拒绝的文章。"
  ],
  "Đã đọc {0}": [
    "Read {0}",
    "已读取 {0}"
  ],
  "{0} chữ, {1} ảnh trong file.": [
    "{0} words, {1} images in file.",
    "文件含 {0} 个字、{1} 张图片。"
  ],
  "Chưa có file": [
    "No file selected",
    "未选择文件"
  ],
  "Chọn file .pdf, .docx, .txt hoặc .md.": [
    "Choose a .pdf, .docx, .txt or .md file.",
    "请选择 .pdf、.docx、.txt 或 .md 文件。"
  ],
  "Có tiêu đề": [
    "Title provided",
    "已有标题"
  ],
  "{0} ký tự": [
    "{0} characters",
    "{0} 个字符"
  ],
  "Thiếu tiêu đề": [
    "Missing title",
    "缺少标题"
  ],
  "Người đọc và trợ lý AI cần tiêu đề để tìm bài.": [
    "Readers and AI need a title to find the article.",
    "读者和 AI 需要标题来查找文章。"
  ],
  "Có tác giả / nguồn": [
    "Author/source provided",
    "已有作者或来源"
  ],
  "Thiếu tác giả / nguồn": [
    "Missing author/source",
    "缺少作者或来源"
  ],
  "Ghi rõ ai viết hoặc tài liệu của đơn vị nào.": [
    "Specify the author or organization responsible for the document.",
    "请注明作者或文档所属机构。"
  ],
  "Đủ nội dung": [
    "Sufficient content",
    "内容充足"
  ],
  "Khoảng {0} phút đọc.": [
    "About {0} min read.",
    "约 {0} 分钟阅读。"
  ],
  "Nội dung quá ngắn": [
    "Content too short",
    "内容过短"
  ],
  "Cần ít nhất {0} ký tự.": [
    "At least {0} characters required.",
    "至少需要 {0} 个字符。"
  ],
  "Có tóm tắt": [
    "Summary provided",
    "已有摘要"
  ],
  "{0}/{1} ký tự": [
    "{0}/{1} characters",
    "{0}/{1} 个字符"
  ],
  "Tóm tắt chưa vừa": [
    "Summary length unsuitable",
    "摘要长度不合适"
  ],
  "Chưa có tóm tắt": [
    "Missing summary",
    "缺少摘要"
  ],
  "Nên 20–{0} ký tự.": [
    "Recommended: 20–{0} characters.",
    "建议 20–{0} 个字符。"
  ],
  "Hệ thống sẽ cắt đầu bài, dễ bị cụt giữa câu.": [
    "The system will truncate the article opening, possibly mid-sentence.",
    "系统将截取文章开头，可能在句中截断。"
  ],
  "Có ảnh bìa": [
    "Cover image provided",
    "已有封面图"
  ],
  "Hiện trên thẻ bài và đầu trang đọc.": [
    "Shown on article cards and the reading page.",
    "显示在文章卡片及阅读页顶部。"
  ],
  "Chưa có ảnh bìa": [
    "Missing cover image",
    "缺少封面图"
  ],
  "Bài sẽ dùng ảnh bìa mặc định của danh mục.": [
    "The category's default cover will be used.",
    "将使用分类的默认封面。"
  ],
  "Nguồn ảnh": [
    "Image credit",
    "图片来源"
  ],
  "Bài không có ảnh.": [
    "No images in this article.",
    "文章没有图片。"
  ],
  "Thiếu nguồn ảnh": [
    "Missing image credit",
    "缺少图片来源"
  ],
  "Ghi ảnh do ai chụp hoặc lấy từ đâu và có quyền dùng.": [
    "Identify the photographer or source and confirm permission to use the image.",
    "请注明摄影者或图片来源并确认使用权限。"
  ],
  "Ảnh có chú thích": [
    "Images have captions",
    "图片已有说明"
  ],
  "{0} ảnh trong bài": [
    "{0} images in the article",
    "文章中有 {0} 张图片"
  ],
  "{0} ảnh chưa có chú thích": [
    "{0} images missing captions",
    "{0} 张图片缺少说明"
  ],
  "Viết chú thích trong ![chú thích](…).": [
    "Write captions in ![caption](…).",
    "在 ![说明](…) 中填写图片说明。"
  ],
  "{0} tiêu đề mục": [
    "{0} section headings",
    "{0} 个章节标题"
  ],
  "Trang đọc sẽ có mục lục.": [
    "The reading page will include a table of contents.",
    "阅读页将显示目录。"
  ],
  "Chưa chia mục": [
    "Missing sections",
    "尚未分节"
  ],
  "Thêm ít nhất 2 dòng “## Tiêu đề mục”.": [
    "Add at least two “## Section heading” lines.",
    "至少添加两行“## 章节标题”。"
  ],
  "Không tìm thấy chữ trong file. PDF dạng ảnh scan cần chuyển sang Word hoặc gõ lại.": [
    "No text found. Scanned PDFs need conversion to Word or manual transcription.",
    "未找到文本。扫描版 PDF 需转换为 Word 或手动录入。"
  ],
  "Đã gửi bài \"{0}\" vào hàng chờ duyệt.": [
    "Submitted “{0}” for review.",
    "已提交“{0}”等待审核。"
  ],
  "Không thể lưu bài viết: {0}": [
    "Unable to save article: {0}",
    "无法保存文章：{0}"
  ],
  "Tiêu đề mục": [
    "Section heading",
    "章节标题"
  ],
  "Tiêu đề phụ": [
    "Subheading",
    "小标题"
  ],
  "In đậm": [
    "Bold",
    "加粗"
  ],
  "Gạch đầu dòng": [
    "Bullet list",
    "项目列表"
  ],
  "Câu trích nổi bật": [
    "Block quote",
    "引用段落"
  ],
  "Chỉ nhận": [
    "Only accepts",
    "仅接受"
  ],
  "hoặc": [
    "or",
    "或"
  ],
  "bài tự viết": [
    "original articles",
    "自行撰写的文章"
  ],
  ". Không dán link và không lấy bài tự động từ trang web khác.": [
    ". Do not paste links or automatically import other websites' articles.",
    "。请勿粘贴链接或自动抓取其他网站的文章。"
  ],
  "Đang đọc file…": [
    "Reading file…",
    "正在读取文件…"
  ],
  "Chọn file PDF, Word, TXT hoặc Markdown": [
    "Select PDF, Word, TXT or Markdown",
    "选择 PDF、Word、TXT 或 Markdown 文件"
  ],
  ".pdf, .docx, .txt hoặc .md, tối đa 10 MB. Chữ, tiêu đề mục và ảnh trong file Word được tách ra để bạn chỉnh trước khi gửi.": [
    ".pdf, .docx, .txt or .md, up to 10 MB. Word text, headings and images are extracted for editing before submission.",
    "支持 .pdf、.docx、.txt 或 .md，最大 10 MB。Word 文本、标题和图片将被提取以供提交前编辑。"
  ],
  "PDF dạng ảnh scan không đọc được chữ, hãy dùng file Word hoặc PDF xuất từ Word. File TXT và Markdown cần lưu dạng UTF-8.": [
    "Scanned PDFs cannot be read as text. Use Word or a PDF exported from Word. TXT and Markdown must use UTF-8.",
    "扫描版 PDF 无法读取文字。请使用 Word 或 Word 导出的 PDF。TXT 和 Markdown 文件须采用 UTF-8 编码。"
  ],
  "Đổi file": [
    "Change file",
    "更换文件"
  ],
  "Ảnh tìm thấy trong file · chọn một ảnh làm ảnh bìa": [
    "Images found in file · select a cover",
    "文件中的图片 · 选择封面图"
  ],
  "Ảnh bìa": [
    "Cover image",
    "封面图"
  ],
  "Chọn làm ảnh bìa": [
    "Use as cover",
    "设为封面"
  ],
  "Ảnh bìa đã chọn": [
    "Selected cover",
    "已选封面图"
  ],
  "JPG, PNG hoặc WEBP, ảnh ngang 16:9, tối đa 5 MB. Không có thì dùng ảnh mặc định của danh mục.": [
    "JPG, PNG or WEBP, landscape 16:9, up to 5 MB. Otherwise use the category default.",
    "JPG、PNG 或 WEBP，横向 16:9，最大 5 MB。未上传则使用分类默认图片。"
  ],
  "Đang tải…": [
    "Uploading…",
    "上传中…"
  ],
  "Tải ảnh bìa": [
    "Upload cover",
    "上传封面"
  ],
  "Gỡ ảnh bìa": [
    "Remove cover",
    "移除封面"
  ],
  "Tiêu đề *": [
    "Title *",
    "标题 *"
  ],
  "Ví dụ: Giảm muối trong bữa ăn hằng ngày": [
    "Example: Reducing salt in daily meals",
    "例如：减少日常饮食中的盐分"
  ],
  "Tóm tắt 1–2 câu": [
    "Summary (1–2 sentences)",
    "摘要（1–2 句）"
  ],
  "Hiện trên thẻ bài viết và ngay dưới tiêu đề trang đọc.": [
    "Displayed on the article card and below the reading page title.",
    "显示在文章卡片及阅读页标题下方。"
  ],
  "Tác giả / nguồn *": [
    "Author / source *",
    "作者 / 来源 *"
  ],
  "Ví dụ: Chuyên gia HealthyRoute": [
    "Example: HealthyRoute expert",
    "例如：HealthyRoute 专家"
  ],
  "URL nguồn bài viết (không bắt buộc)": [
    "Article source URL (optional)",
    "文章来源 URL（可选）"
  ],
  "Ví dụ: Ảnh do HealthyRoute chụp": [
    "Example: Photo by HealthyRoute",
    "例如：HealthyRoute 拍摄的照片"
  ],
  "Nội dung *": [
    "Content *",
    "内容 *"
  ],
  "Chế độ nội dung": [
    "Content mode",
    "内容模式"
  ],
  "Soạn": [
    "Edit",
    "编辑"
  ],
  "Xem như người đọc": [
    "Reader preview",
    "读者预览"
  ],
  "Định dạng": [
    "Formatting",
    "格式"
  ],
  "Đang tải ảnh…": [
    "Uploading image…",
    "正在上传图片…"
  ],
  "Chèn ảnh": [
    "Insert image",
    "插入图片"
  ],
  "Nội dung bài viết": [
    "Article content",
    "文章内容"
  ],
  "Chưa phân loại": [
    "Uncategorized",
    "未分类"
  ],
  "phút đọc": [
    "min read",
    "分钟阅读"
  ],
  "[Chưa có tiêu đề]": [
    "[Untitled]",
    "[无标题]"
  ],
  "Chưa có nội dung.": [
    "No content yet.",
    "暂无内容。"
  ],
  "Kiểm tra trước khi gửi duyệt": [
    "Pre-submission checklist",
    "提交审核前检查"
  ],
  "Lỗi đỏ phải sửa mới gửi được, cảnh báo cam nên sửa.": [
    "Fix red errors before submitting; orange warnings are recommendations.",
    "红色错误必须修复后才能提交，橙色警告建议修复。"
  ],
  "Đang gửi…": [
    "Submitting…",
    "提交中…"
  ],
  "Sửa lỗi đỏ để gửi duyệt": [
    "Fix errors before submitting",
    "修复错误后提交审核"
  ],
  "Gửi duyệt": [
    "Submit for review",
    "提交审核"
  ],
  "Duyệt hồ sơ y tế": [
    "Medical review",
    "医疗档案审核"
  ],
  "Duyệt hồ sơ y tế (MEDICAL)": [
    "Medical record review (MEDICAL)",
    "医疗档案审核（MEDICAL）"
  ],
  "Xem xét hồ sơ đã che định danh, phê duyệt mức năng lượng mục tiêu và hướng dẫn dinh dưỡng chung. Lưu ý: chuyên gia duyệt mức năng lượng & hướng dẫn chung, không duyệt từng món ăn.": [
    "Review de-identified records, approve calorie targets and general nutrition guidance. Experts approve calorie targets and general guidance, not individual meals.",
    "审核去标识化档案、批准目标能量及一般营养指导。专家审核目标能量和一般指导，不逐一审核餐食。"
  ],
  "Chờ duyệt (PENDING)": [
    "Pending (PENDING)",
    "待审核（PENDING）"
  ],
  "Đã duyệt (APPROVED)": [
    "Approved (APPROVED)",
    "已批准（APPROVED）"
  ],
  "Điều chỉnh (ADJUSTED)": [
    "Adjusted (ADJUSTED)",
    "已调整（ADJUSTED）"
  ],
  "Gặp bác sĩ (SEE_DOCTOR)": [
    "See a doctor (SEE_DOCTOR)",
    "建议就医（SEE_DOCTOR）"
  ],
  "Thoát diện (CLEARED)": [
    "Cleared (CLEARED)",
    "解除审核（CLEARED）"
  ],
  "Chờ duyệt": [
    "Pending",
    "待审核"
  ],
  "Đã duyệt": [
    "Approved",
    "已批准"
  ],
  "Điều chỉnh": [
    "Adjusted",
    "已调整"
  ],
  "Gặp bác sĩ": [
    "See a doctor",
    "建议就医"
  ],
  "Thoát diện kiểm soát": [
    "Cleared",
    "解除审核"
  ],
  "Đã thay thế": [
    "Superseded",
    "已替代"
  ],
  "Tất cả": [
    "All",
    "全部"
  ],
  "Hồ sơ ban đầu": [
    "Initial record",
    "初始档案"
  ],
  "Sau báo cáo tiến độ": [
    "After progress report",
    "进度报告后"
  ],
  "Quá hạn check-in": [
    "Overdue check-in",
    "评估逾期"
  ],
  "Hồ sơ vừa thay đổi": [
    "Profile recently updated",
    "档案刚更新"
  ],
  "Chỉ định hết hạn": [
    "Directive expired",
    "指导已过期"
  ],
  "Gửi lại sau khám": [
    "Resubmitted after medical visit",
    "就医后重新提交"
  ],
  "Duy trì cân nặng": [
    "Maintain weight",
    "维持体重"
  ],
  "Theo chỉ định y tế": [
    "Follow medical guidance",
    "遵循医疗指导"
  ],
  "Không tải được danh sách hồ sơ y tế.": [
    "Unable to load medical records.",
    "无法加载医疗档案列表。"
  ],
  "Không thể mở chi tiết hồ sơ y tế.": [
    "Unable to open medical record details.",
    "无法打开医疗档案详情。"
  ],
  "Đã xử lý hồ sơ với quyết định: {0}.": [
    "Record processed with decision: {0}.",
    "档案已处理，决定：{0}。"
  ],
  "Không thể lưu quyết định duyệt y tế.": [
    "Unable to save the medical review decision.",
    "无法保存医疗审核决定。"
  ],
  "Đang tải hàng đợi…": [
    "Loading queue…",
    "正在加载队列…"
  ],
  "Không có yêu cầu duyệt nào ở trạng thái {0}.": [
    "No review requests in status {0}.",
    "状态 {0} 下暂无审核请求。"
  ],
  "Không có": [
    "None",
    "无"
  ],
  "Người dùng đã rút đồng ý MEDICAL_REVIEW": [
    "The user has withdrawn MEDICAL_REVIEW consent",
    "用户已撤回 MEDICAL_REVIEW 同意"
  ],
  "Xem hồ sơ & Duyệt": [
    "View record & review",
    "查看档案并审核"
  ],
  "Xem chi tiết": [
    "View details",
    "查看详情"
  ],
  "Đang tải chi tiết ẩn danh…": [
    "Loading de-identified details…",
    "正在加载去标识化详情…"
  ],
  "Chọn một hồ sơ ở danh sách bên trái để xem chi tiết ẩn danh và đưa ra quyết định.": [
    "Select a record on the left to view de-identified details and make a decision.",
    "请在左侧选择档案，查看去标识化详情并作出决定。"
  ],
  "Chi tiết hồ sơ ẩn danh": [
    "De-identified record details",
    "去标识化档案详情"
  ],
  "Mã yêu cầu:": [
    "Request ID:",
    "请求 ID："
  ],
  "· Nguồn:": [
    "· Source:",
    "· 来源："
  ],
  "Giới tính / Khoảng tuổi:": [
    "Sex / age range:",
    "性别 / 年龄范围："
  ],
  "Chiều cao / Cân nặng:": [
    "Height / weight:",
    "身高 / 体重："
  ],
  "Thông tin người dùng gửi kèm (đã che định danh):": [
    "User-submitted information (de-identified):",
    "用户提交的补充信息（已去标识化）："
  ],
  "Tóm tắt Đợt theo dõi #": [
    "Check-in summary #",
    "评估阶段摘要 #"
  ],
  "Trạng thái:": [
    "Status:",
    "状态："
  ],
  "· Tuân thủ:": [
    "· Adherence:",
    "· 遵循率："
  ],
  "% · Biến thiên cân:": [
    "% · Weight change:",
    "% · 体重变化："
  ],
  "Ghi chú:": [
    "Notes:",
    "备注："
  ],
  "Quyết định chuyên môn": [
    "Expert decision",
    "专业决定"
  ],
  "Kết quả duyệt": [
    "Review outcome",
    "审核结果"
  ],
  "APPROVED — Chấp thuận giữ cấu hình / tiếp tục lộ trình": [
    "APPROVED — Keep settings / continue plan",
    "APPROVED — 同意保留配置 / 继续计划"
  ],
  "ADJUSTED — Chỉ định điều chỉnh mới (yêu cầu tạo lại lộ trình)": [
    "ADJUSTED — New guidance (regenerate plan)",
    "ADJUSTED — 新的调整指导（需重新生成计划）"
  ],
  "SEE_DOCTOR — Khuyến nghị đi khám bác sĩ trực tiếp (khóa lộ trình)": [
    "SEE_DOCTOR — Recommend in-person medical visit (plan locked)",
    "SEE_DOCTOR — 建议线下就医（锁定计划）"
  ],
  "CLEARED — Thoát diện kiểm soát y tế": [
    "CLEARED — Release from medical review",
    "CLEARED — 解除医疗审核"
  ],
  "(không khả dụng vì hồ sơ vẫn thuộc diện duyệt)": [
    "(unavailable because this record still requires review)",
    "（档案仍需审核，暂不可用）"
  ],
  "Mức kcal chỉ định (tùy chọn với APPROVED)": [
    "Prescribed calorie target (optional for APPROVED)",
    "指定热量目标（APPROVED 时可选）"
  ],
  "Chấp thuận - giữ cấu hình / tiếp tục lộ trình": [
    "Approve - keep settings / continue plan",
    "批准 - 保留配置 / 继续计划"
  ],
  "Điều chỉnh chỉ định mới - yêu cầu tạo lại lộ trình": [
    "New guidance - regenerate plan",
    "调整指导 - 需重新生成计划"
  ],
  "Khuyến nghị khám bác sĩ trực tiếp - khóa lộ trình": [
    "Recommend in-person doctor visit - lock plan",
    "建议线下就医 - 锁定计划"
  ],
  "Thoát diện kiểm soát y tế (trở về luồng thường)": [
    "Release from medical review (return to normal flow)",
    "解除医疗审核（恢复常规流程）"
  ],
  "Mức kcal chỉ định (tùy chọn khi chấp thuận)": [
    "Prescribed calorie target (optional when approving)",
    "指定热量目标（批准时可选）"
  ],
  "Để trống = giữ công thức chuẩn": [
    "Leave blank to keep standard formula",
    "留空以保留标准公式"
  ],
  "VD: 1750": [
    "Example: 1750",
    "例如：1750"
  ],
  "Sàn an toàn: Nam ≥ 1500 kcal, Nữ ≥ 1200 kcal, trần 4000 kcal.": [
    "Safety floor: male ≥ 1500 kcal, female ≥ 1200 kcal; ceiling 4000 kcal.",
    "安全下限：男性 ≥ 1500 kcal，女性 ≥ 1200 kcal；上限 4000 kcal。"
  ],
  "Hiệu lực chỉ định (ngày)": [
    "Guidance validity (days)",
    "指导有效期（天）"
  ],
  "Hướng dẫn chung (không gửi tới Gemini)": [
    "General guidance (not sent to Gemini)",
    "一般指导（不发送至 Gemini）"
  ],
  "Ví dụ: Ưu tiên tinh bột hấp thu chậm, chia nhỏ bữa...": [
    "Example: prioritize slowly absorbed carbohydrates, split meals…",
    "例如：优先选择缓慢吸收的碳水化合物，少量多餐…"
  ],
  "Tham khảo vi chất / đa lượng (chưa tự động kiểm soát)": [
    "Micro/macronutrient references (not automatically enforced)",
    "微量及宏量营养素参考（尚未自动控制）"
  ],
  "Ví dụ: Hạn chế natri < 2000 mg/ngày (chỉ mang tính tham khảo cho người dùng)": [
    "Example: limit sodium to < 2000 mg/day (user reference only)",
    "例如：钠摄入量 < 2000 mg/天（仅供用户参考）"
  ],
  "Nguồn tham khảo y khoa": [
    "Medical reference",
    "医学参考来源"
  ],
  "VD: Khuyến nghị VDD 2024": [
    "Example: VDD recommendations 2024",
    "例如：VDD 2024 年建议"
  ],
  "Theo y lệnh trực tiếp của bác sĩ": [
    "Direct physician order",
    "遵循医生直接医嘱"
  ],
  "Nhận xét gửi người dùng": [
    "Feedback for user",
    "发送给用户的评语"
  ],
  "Giải thích ngắn gọn lý do quyết định…": [
    "Briefly explain the decision…",
    "简要说明决定原因…"
  ],
  "Đang lưu…": [
    "Saving…",
    "保存中…"
  ],
  "Xác nhận quyết định": [
    "Confirm decision",
    "确认决定"
  ],
  "Hồ sơ này đã được xử lý (": [
    "This record has been processed (",
    "此档案已处理（"
  ],
  "Nhận xét:": [
    "Feedback:",
    "评语："
  ],
  "Chỉ định #": [
    "Directive #",
    "指导 #"
  ],
  "Dùng công thức chuẩn": [
    "Use standard formula",
    "使用标准公式"
  ],
  "· Hết hạn:": [
    "· Expires:",
    "· 到期："
  ],
  "HTTP 502": [
    "Unable to reach the upstream service (HTTP 502)",
    "无法连接上游服务（HTTP 502）"
  ],
  "## Tiêu đề mục đầu tiên\n\nViết đoạn mở đầu ở đây. Để một dòng trống giữa hai đoạn.\n\n- Gạch đầu dòng\n\n> Câu trích nổi bật": [
    "## First section heading\n\nWrite your introduction here. Leave a blank line between paragraphs.\n\n- Bullet point\n\n> Block quote",
    "## 第一个章节标题\n\n在此撰写开头。段落之间留一空行。\n\n- 项目列表\n\n> 引用段落"
  ],
  "Tên danh mục phải có từ 2-100 ký tự.": [
    "Category names must be 2–100 characters.",
    "分类名称须为 2–100 个字符。"
  ],
  "Tên danh mục phải chứa chữ cái.": [
    "Category name must contain letters.",
    "分类名称须包含字母。"
  ],
  "Tên danh mục không được chứa emoji hoặc ký tự đặc biệt.": [
    "Category names cannot contain emoji or special characters.",
    "分类名称不得包含表情符号或特殊字符。"
  ],
  "Kiến thức dinh dưỡng": [
    "Nutrition knowledge",
    "营养知识"
  ],
  "Đính chính phản hồi AI": [
    "AI response correction",
    "AI 回复更正"
  ],
  "Chờ xử lý": [
    "Pending",
    "待处理"
  ],
  "Đã đính chính": [
    "Resolved",
    "已更正"
  ],
  "Đã bỏ qua": [
    "Dismissed",
    "已忽略"
  ],
  "Xem & Xử lý": [
    "View & Resolve",
    "查看并处理"
  ],
  "Chọn một báo cáo ở danh sách bên trái để xem nội dung câu hỏi, câu trả lời AI và xử lý.": [
    "Select a report on the left to view the question, AI reply, and take action.",
    "请在左侧选择举报项以查看问题、AI 回复并处理。"
  ],
  "Kiểm duyệt các câu trả lời AI bị người dùng báo cáo, gửi đính chính chuyên môn và đề xuất tài liệu chờ duyệt nếu cần bổ sung tri thức.": [
    "Review reported AI answers, send expert corrections, and submit pending documents for human approval before RAG indexing.",
    "审核被举报的 AI 回复、发送专业更正并在需要补充知识时提交待审文档。"
  ],
  "Đề xuất đưa vào hàng đợi Duyệt tài liệu (cần chuyên viên duyệt trước khi AI học)": [
    "Submit to Document Review queue (requires human approval before RAG learning)",
    "提交至文档审核队列（需人工审核后 AI 方可学习）"
  ],
  "Bản đính chính sẽ vào trạng thái Chờ duyệt ở mục Duyệt tài liệu; con người kiểm tra và bấm Duyệt thì AI mới dùng trong RAG.": [
    "This correction enters Pending status in Document Review; it is only indexed into RAG after human approval.",
    "该更正将进入文档审核待审状态；人工批准后才会编入 RAG。"
  ],
  "Đã gửi đính chính tới người dùng và chuyển cặp Hỏi-Đáp sang hàng đợi Duyệt tài liệu (chưa tự đưa vào RAG cho đến khi được duyệt).": [
    "Correction sent to the user and Q&A queued in Document Review (not auto-indexed into RAG until approved).",
    "已向用户发送更正，并将问答转入文档审核队列（批准前不会自动编入 RAG）。"
  ],
  "Cần bổ sung hồ sơ": [
    "Needs more info",
    "需补充资料"
  ],
  "Yêu cầu bổ sung hồ sơ - người dùng nhập thêm thông tin": [
    "Request more profile info - ask user to supplement details",
    "要求补充资料 - 请用户补充信息"
  ],
  "Vui lòng nhập nhận xét nêu rõ thông tin cần người dùng bổ sung.": [
    "Please enter a note specifying what details the user needs to provide.",
    "请填写说明需要用户补充的具体信息。"
  ],
  "Duyệt lộ trình AI": [
    "AI Plan Review",
    "AI 计划审核"
  ],
  "Kiểm tra lộ trình do AI tạo sau khi đã duyệt hồ sơ y tế, chỉnh sửa món ăn/bài tập chưa hợp lý và phê duyệt kích hoạt cho người dùng.": [
    "Inspect AI-generated plans after medical profile approval, edit unsuitable meals/exercises, and approve activation for the user.",
    "在医疗档案初审通过后复核 AI 生成的计划，修改不合理的餐食或运动并批准启用。"
  ],
  "Chờ duyệt cấp 2": [
    "Pending Tier-2 Review",
    "待二级审核"
  ],
  "Đã kích hoạt": [
    "Activated",
    "已启用"
  ],
  "Đã yêu cầu tạo lại": [
    "Regeneration requested",
    "已要求重新生成"
  ],
  "Đã hoàn thành": [
    "Completed",
    "已完成"
  ],
  "Đang tải danh sách lộ trình…": [
    "Loading plan review queue…",
    "正在加载计划队列…"
  ],
  "Không có lộ trình nào ở trạng thái {0}.": [
    "No plans in status {0}.",
    "状态 {0} 下暂无计划。"
  ],
  "ngày": [
    "days",
    "天"
  ],
  "Đã hiệu chỉnh": [
    "Edited",
    "已修改"
  ],
  "Đang tải chi tiết lộ trình…": [
    "Loading plan details…",
    "正在加载计划详情…"
  ],
  "Chọn một lộ trình ở danh sách bên trái để kiểm tra, chỉnh sửa và phê duyệt.": [
    "Select a plan on the left to inspect, edit, and approve.",
    "请在左侧选择一项计划进行复核、修改和批准。"
  ],
  "Chi tiết lộ trình AI (v{0})": [
    "AI Plan Details (v{0})",
    "AI 计划详情 (v{0})"
  ],
  "Chỉ định cấp 1 v{0}:": [
    "Tier-1 Directive v{0}:",
    "一级医疗指导 v{0}："
  ],
  "Backend đã kiểm tra: Đạt an toàn (Kcal, dị ứng, ràng buộc y tế)": [
    "Backend safety check passed (calories, allergies, medical rules)",
    "后端安全校验通过（热量、过敏与医疗约束）"
  ],
  "Chưa đạt kiểm tra an toàn của Backend - cần chỉnh sửa trước khi phê duyệt": [
    "Backend safety check failed - edit the plan before approving",
    "后端安全校验未通过 - 请修改后再批准"
  ],
  "Lưu ý từ khóa thực đơn:": [
    "Menu keyword notices:",
    "菜单关键词提示："
  ],
  "Mục tiêu kcal/ngày": [
    "Daily calorie target",
    "每日热量目标"
  ],
  "Ngày": [
    "Day",
    "第"
  ],
  "Tổng bữa trong ngày:": [
    "Daily meal total:",
    "当日餐食总热量："
  ],
  "Tên món ăn & định lượng": [
    "Dish name & portion",
    "菜名与分量"
  ],
  "Vận động": [
    "Exercise",
    "运动"
  ],
  "Tên bài tập trong danh mục": [
    "Catalog exercise name",
    "目录运动名称"
  ],
  "phút": [
    "min",
    "分钟"
  ],
  "Ghi chú chuyên viên (hiển thị cho người dùng)": [
    "Specialist note (shown to user)",
    "专家备注（向用户展示）"
  ],
  "Ví dụ: Đã điều chỉnh bữa tối nhẹ đạm hơn phù hợp chỉ định...": [
    "Example: Adjusted dinner with lighter protein per directive...",
    "例如：按医嘱调轻晚餐蛋白..."
  ],
  "Yêu cầu tạo lại": [
    "Request regeneration",
    "要求重新生成"
  ],
  "Lưu & Kiểm tra lại": [
    "Save & Re-validate",
    "保存并重新校验"
  ],
  "Phê duyệt & Kích hoạt lộ trình": [
    "Approve & Activate Plan",
    "批准并启用计划"
  ],
  "Đã lưu chỉnh sửa và vượt qua kiểm tra an toàn của Backend.": [
    "Edits saved and backend safety checks passed.",
    "修改已保存并通过后端安全校验。"
  ],
  "Đã lưu bản nháp nhưng vẫn còn cảnh báo an toàn cần sửa trước khi kích hoạt.": [
    "Draft saved, but backend safety issues still block activation.",
    "草稿已保存，但仍存在安全问题需修改后再启用。"
  ],
  "Bạn vừa chỉnh sửa nội dung: hãy bấm \"Lưu & Kiểm tra lại\" trước khi phê duyệt kích hoạt.": [
    "You have unsaved edits: click \"Save & Re-validate\" before approving activation.",
    "您有未保存的修改：请先点击“保存并重新校验”再批准启用。"
  ],
  "Đã phê duyệt và kích hoạt lộ trình cho người dùng.": [
    "Plan approved and activated for the user.",
    "已批准并为用户启用该计划。"
  ],
  "Đã từ chối bản nháp và yêu cầu tạo lại lộ trình mới.": [
    "Draft rejected and regeneration requested.",
    "已退回草稿并要求重新生成新计划。"
  ],
  "Vui lòng nhập nhận xét/lý do yêu cầu tạo lại lộ trình.": [
    "Please enter a reason for requesting regeneration.",
    "请输入要求重新生成计划的原因。"
  ]
};

export function useAdminTranslation() {
  const { tr, lang, locale } = usePageTranslation();
  const trAdmin = (key, ...values) => {
    if (typeof key !== 'string') return key;
    const text = lang === 'vi' ? key : (Object.hasOwn(dictionary, key) ? dictionary[key][lang === 'en' ? 0 : 1] : tr(key));
    return values.length ? text.replace(/\{(\d+)\}/g, (match, index) => values[Number(index)] ?? match) : text;
  };
  return { trAdmin, adminLocale: locale };
}
