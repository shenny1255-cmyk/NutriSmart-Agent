export const dictionary={
 "Thử lại":["Retry","重试"],
 "Bữa ăn":["Meals", "饮食"],
 "Ghi lại bữa ăn và theo dõi sức khỏe":["Log meals and track your health", "记录饮食并追踪健康"],
 "Bước chân hôm nay":["Steps today", "今日步数"],
 "Đã đồng bộ":["Synced", "已同步"],
 "Cảm biến chỉ hoạt động khi mở mục Bước chân. Có thể nhập số bước thủ công.":["The sensor runs only while the Steps screen is open. You can also enter steps manually.", "传感器仅在步数页面打开时运行，也可以手动输入步数。"],
 "Dừng đếm bước":["Stop counting", "停止计步"],
 "Bật đếm bước":["Start counting", "开始计步"],
 "Cảm biến bước chân":["Pedometer", "计步传感器"],
 "Ước tính bằng gia tốc kế":["Accelerometer estimate", "加速度计估算"],
 "Chưa cấp quyền cảm biến.":["Sensor permission not granted.", "未授予传感器权限。"],
 "Thiết bị không hỗ trợ cảm biến.":["Sensor unavailable.", "设备不支持传感器。"],
 "Đồng bộ ngay":["Sync now", "立即同步"],
 "Đã đồng bộ bước chân.":["Steps synced.", "步数已同步。"],
 "Cập nhật bước chân":["Update steps", "更新步数"],
 "Số bước chân":["Step count", "步数"],
 "Thay thế số bước đã lưu hôm nay?":["Replace today’s saved step count?", "替换今天已保存的步数？"],
 "Mục tiêu vận động":["Activity target", "运动目标"],
 "Đã hoàn thành":["Completed", "已完成"],
 "Chỉ cập nhật bước chân của ngày hôm nay.":["Only today’s steps can be updated.", "只能更新今日步数。"],
 'Tổng quan':['Overview','总览'],'Lộ trình':['Health plan','健康计划'],'Nhật ký':['Diary','日记'],'Phân tích món ăn':['Food scan','食物识别'],'Hỏi Trợ lý AI':['AI Assistant','AI 助手'],'Trợ lý AI':['AI Assistant','AI 助手'],'Kho bài viết':['Articles','文章'],'Duyệt tài liệu':['Review documents','审核文档'],'Duyệt phản hồi AI':['Review AI responses','审核 AI 回复'],'Người dùng':['Users','用户'],'Danh mục':['Categories','分类'],'Nhật ký hệ thống':['Audit log','系统日志'],'Hồ sơ cá nhân':['Profile','个人资料'],'Đăng xuất':['Sign out','退出登录'],'Không gian sức khỏe':['Health workspace','健康空间'],'Tài khoản':['Account','账户'],'Quản trị viên':['Administrator','管理员'],'Chuyên gia':['Expert','专家'],'Thành viên':['Member','会员'],'Giao diện':['Appearance','外观'],'Ngôn ngữ':['Language','语言'],'Sáng':['Light','浅色'],'Tối':['Dark','深色'],'Hệ thống':['System','跟随系统'],'Mục tiêu cần nạp':['Daily calorie target','每日热量目标'],'Thời lượng chương trình':['Plan duration','计划时长'],'Số đợt Check-in':['Check-in periods','评估阶段'],'Tạo lộ trình mới':['Create new plan','创建新计划'],'Lộ trình cá nhân hóa':['Personalized plan','个性化计划'],'Nhật ký hằng ngày':['Daily diary','每日日记'],'Toàn bộ lộ trình':['Full plan','完整计划'],'Thiết lập lộ trình':['Plan settings','计划设置'],'Đăng nhập':['Sign in','登录'],'Đăng ký':['Register','注册'],'Tìm kiếm':['Search','搜索'],'Cài đặt':['Settings','设置'],'Bài viết':['Articles','文章'],'Hôm nay':['Today','今天'],'Cân nặng':['Weight','体重'],'Bước chân':['Steps','步数'],'Mục tiêu':['Goal','目标'],'Lưu':['Save','保存'],'Hủy':['Cancel','取消'],'Đóng':['Close','关闭'],'Xem tất cả':['View all','查看全部'],'Trang chủ':['Home','首页'],'Cá nhân':['Profile','我的'],'Khám phá':['Explore','探索'],'Đã nạp':['Consumed','已摄入'],'Đã tiêu hao':['Burned','已消耗'],'Còn lại':['Remaining','剩余'],'Truy cập nhanh':['Quick access','快捷入口'],'Thông báo':['Notifications','通知'],'Thực đơn':['Meal plan','饮食计划'],'Vận động':['Activity','运动'],'Lịch sử':['History','历史'],'Tiếp theo':['Next','下一步'],'Quay lại':['Back','返回'],'Xác nhận':['Confirm','确认'],'Tháng':['Month','月'],'Ngày':['Day','天'],'Tạo lộ trình':['Create plan','创建计划'],'Phân bổ thực tế':['Actual allocation','实际分配']
};

export const translate=(x,lang)=>lang==='vi'?x:(dictionary[x]?.[lang==='en'?0:1]||x);
