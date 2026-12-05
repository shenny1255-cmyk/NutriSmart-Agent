import React, {createContext,useContext,useEffect,useState,useRef} from 'react';
import { Globe, Sun, Moon, Monitor, Check } from 'lucide-react';
const dictionary={
 'Hồ sơ y tế':['Medical records','医疗档案'],
 'Tổng quan':['Overview','总览'],'Lộ trình':['Health plan','健康计划'],'Nhật ký':['Diary','日记'],'Phân tích món ăn':['Food scan','食物识别'],'Hỏi Trợ lý AI':['AI Assistant','AI 助手'],'Trợ lý AI':['AI Assistant','AI 助手'],'Kho bài viết':['Articles','文章'],'Duyệt tài liệu':['Review documents','审核文档'],'Duyệt phản hồi AI':['Review AI responses','审核 AI 回复'],'Người dùng':['Users','用户'],'Danh mục':['Categories','分类'],'Nhật ký hệ thống':['Audit log','系统日志'],'Hồ sơ cá nhân':['Profile','个人资料'],'Đăng xuất':['Sign out','退出登录'],'Không gian sức khỏe':['Health workspace','健康空间'],'Tài khoản':['Account','账户'],'Quản trị viên':['Administrator','管理员'],'Chuyên gia':['Expert','专家'],'Thành viên':['Member','会员'],'Giao diện':['Appearance','外观'],'Ngôn ngữ':['Language','语言'],'Sáng':['Light','浅色'],'Tối':['Dark','深色'],'Hệ thống':['System','跟随系统'],'Mục tiêu cần nạp':['Daily calorie target','每日热量目标'],'Thời lượng chương trình':['Plan duration','计划时长'],'Số đợt Check-in':['Check-in periods','评估阶段'],'Tạo lộ trình mới':['Create new plan','创建新计划'],'Lộ trình cá nhân hóa':['Personalized plan','个性化计划'],'Nhật ký hằng ngày':['Daily diary','每日日记'],'Toàn bộ lộ trình':['Full plan','完整计划'],'Thiết lập lộ trình':['Plan settings','计划设置'],'Đăng nhập':['Sign in','登录'],'Đăng ký':['Register','注册'],'Tìm kiếm':['Search','搜索'],'Cài đặt':['Settings','设置'],'Bài viết':['Articles','文章'],'Hôm nay':['Today','今天'],'Cân nặng':['Weight','体重'],'Bước chân':['Steps','步数'],'Mục tiêu':['Goal','目标'],'Lưu':['Save','保存'],'Hủy':['Cancel','取消'],'Đóng':['Close','关闭'],'Xem tất cả':['View all','查看全部'],'Trang chủ':['Home','首页'],'Cá nhân':['Profile','我的'],'Khám phá':['Explore','探索'],'Đã nạp':['Consumed','已摄入'],'Đã tiêu hao':['Burned','已消耗'],'Còn lại':['Remaining','剩余'],'Truy cập nhanh':['Quick access','快捷入口'],'Thông báo':['Notifications','通知'],'Thực đơn':['Meal plan','饮食计划'],'Vận động':['Activity','运动'],'Lịch sử':['History','历史'],'Tiếp theo':['Next','下一步'],'Quay lại':['Back','返回'],'Xác nhận':['Confirm','确认'],'Tháng':['Month','月'],'Ngày':['Day','天'],'Tạo lộ trình':['Create plan','创建计划'],'Phân bổ thực tế':['Actual allocation','实际分配'],'Sức khỏe mỗi ngày': ['Daily wellness', '每日健康'],
'Theo dõi năng lượng, dinh dưỡng và vận động của bạn.': [
  'Track your energy, nutrition and activity.',
  '追踪您的热量、营养和运动。'
],
'Chưa kết nối backend - đang hiển thị dữ liệu mẫu': [
  'Unable to connect to the server - showing sample data',
  '无法连接服务器，正在显示示例数据'
],
'Dư thừa': ['Excess', '超出热量'],
'Vượt mục tiêu hôm nay': ['Above today’s target', '超出今日目标'],
'Calo nạp vào / tiêu hao': ['Calories consumed / burned', '热量摄入与消耗'],
'7 ngày': ['7 days', '7 天'],
'Nạp vào': ['Consumed', '已摄入'],
'Tiêu hao': ['Burned', '已消耗'],
'Gợi ý bữa ăn tiếp theo': ['Next meal suggestion', '下一餐推荐'],
'Xem lộ trình': ['View plan', '查看计划'],
'Ghi lại hoạt động hôm nay': [
  'Log today’s activity',
  '记录今日活动'
],'bước chân': ['steps', '步'],
'Cập nhật bước chân và bữa ăn trong Nhật ký.': [
  'Update your steps and meals in the diary.',
  '在日记中更新步数和饮食记录。'
],
'Mở Nhật ký': ['Open diary', '打开日记'],
'Chưa có thông báo mới.': ['No new notifications.', '暂无新通知'],

// Bữa ăn
'Bữa sáng': ['Breakfast', '早餐'],
'Bữa trưa': ['Lunch', '午餐'],
'Bữa tối': ['Dinner', '晚餐'],
'Bữa phụ': ['Snack', '加餐'],

// Món ăn gợi ý
'Yến mạch hoa quả tươi': ['Oatmeal with fresh fruit', '新鲜水果燕麦'],
'Salad Gà & Bơ': ['Chicken and avocado salad', '鸡肉牛油果沙拉'],
'Sữa chua & hạt điều': ['Yogurt and cashews', '酸奶配腰果'],
'Cá hồi áp chảo rau củ': [
  'Pan-seared salmon with vegetables',
  '香煎三文鱼配蔬菜'
],

// Ngày trong tuần
'T2': ['Mon', '周一'],
'T3': ['Tue', '周二'],
'T4': ['Wed', '周三'],
'T5': ['Thu', '周四'],
'T6': ['Fri', '周五'],
'T7': ['Sat', '周六'],
'CN': ['Sun', '周日'],

};
const Context=createContext({mode:'system',lang:'vi',setMode:()=>{},setLang:()=>{},t:x=>x});
export function PreferencesProvider({children}){
 const [mode,setMode]=useState(()=>localStorage.getItem('nutri_theme')||'system');
 const [lang,setLang]=useState(()=>localStorage.getItem('nutri_language')||'vi');
 useEffect(() => {
   const sync = () => {
     const hour = new Date().getHours();
     document.documentElement.dataset.theme = mode === 'system' ? (hour >= 7 && hour < 17 ? 'light' : 'dark') : mode;
   };
   sync();
   localStorage.setItem('nutri_theme', mode);
   const timer = window.setInterval(sync, 15000);
   window.addEventListener('focus', sync);
   return () => { window.clearInterval(timer); window.removeEventListener('focus', sync); };
 }, [mode]);
 useEffect(()=>{document.documentElement.lang=lang==='zh'?'zh-Hans':lang;localStorage.setItem('nutri_language',lang);},[lang]);
 const t=x=>lang==='vi'?x:(dictionary[x]?.[lang==='en'?0:1]||x);
 return <Context.Provider value={{mode,lang,setMode,setLang,t}}>{children}</Context.Provider>;
}
export const usePreferences=()=>useContext(Context);
export function PreferenceControls() {
  const { mode, lang, setMode, setLang, t } = usePreferences();

  const [open, setOpen] = useState(null);
  const menuRef = useRef(null);

  const languages = [
    { value: 'vi', label: 'Tiếng Việt' },
    { value: 'en', label: 'English' },
    { value: 'zh', label: '简体中文' },
  ];

  const modes = ['light', 'dark', 'system'];
  const labels = lang === 'zh' ? ['浅色', '深色', '按时段'] : lang === 'en' ? ['Light', 'Dark', 'By time'] : ['Sáng', 'Tối', 'Theo ngày'];
  const modeIndex = Math.max(0, modes.indexOf(mode));
  const ThemeIcon = mode === 'dark' ? Moon : mode === 'light' ? Sun : Monitor;

  useEffect(() => {
    const handleOutside = (event) => {
      if (
        menuRef.current &&
        !menuRef.current.contains(event.target)
      ) {
        setOpen(null);
      }
    };

    const handleEscape = (event) => {
      if (event.key === 'Escape') setOpen(null);
    };

    document.addEventListener('pointerdown', handleOutside);
    document.addEventListener('keydown', handleEscape);

    return () => {
      document.removeEventListener('pointerdown', handleOutside);
      document.removeEventListener('keydown', handleEscape);
    };
  }, []);

  const toggle = (name) => {
    setOpen(current => current === name ? null : name);
  };

  return (
    <div className="mint-preferences" ref={menuRef}>

      {/* Nút ngôn ngữ */}
      <div className="preference-wrapper">
        <button
          type="button"
          className="preference-icon"
          title={t('Ngôn ngữ')}
          aria-label={t('Ngôn ngữ')}
          aria-expanded={open === 'language'}
          onClick={() => toggle('language')}
        >
          <Globe size={20} />
        </button>

        {open === 'language' && (
          <div className="preference-dropdown">

            <div className="preference-heading">
              {t('Ngôn ngữ')}
            </div>

            {languages.map(item => (
              <button
                type="button"
                key={item.value}
                className={`preference-option ${
                  lang === item.value ? 'is-active' : ''
                }`}
                onClick={() => {
                  setLang(item.value);
                  setOpen(null);
                }}
              >
                <span>{item.label}</span>

                {lang === item.value && (
                  <Check size={16} />
                )}
              </button>
            ))}
          </div>
        )}
      </div>

      <button type="button" className="preference-icon"
        title={labels[modeIndex]} aria-label={labels[modeIndex]}
        onClick={() => { setMode(modes[(modeIndex + 1) % modes.length]); setOpen(null); }}>
        <ThemeIcon size={20} />
      </button>
    </div>
  );
}
