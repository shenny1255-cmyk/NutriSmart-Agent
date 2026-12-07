import React, { useCallback, useMemo, useState } from 'react';
import {
  RefreshControl, ScrollView, StatusBar, StyleSheet, Text, TouchableOpacity, View, Alert, ActivityIndicator, TextInput,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useFocusEffect } from '@react-navigation/native';
import {
  Calendar, CalendarCheck, CheckCircle2, Circle, Dumbbell, Flame, RefreshCw,
  Target, Utensils,
} from 'lucide-react-native';

import { usePreferences } from '../context/PreferencesContext';
import { api } from '../services/api';
import { EmptyState, ErrorState, LoadingSkeleton } from '../components/AsyncState';
import { OfflineBanner } from '../components/OfflineBanner';
import { LogoMark } from '../components/Logo';

function localToday() {
  const value = new Date();
  const month = String(value.getMonth() + 1).padStart(2, '0');
  const day = String(value.getDate()).padStart(2, '0');
  return `${value.getFullYear()}-${month}-${day}`;
}

function dateFromIso(value) {
  const [year, month, day] = String(value).split('-').map(Number);
  return new Date(Date.UTC(year, month - 1, day));
}

function addDays(value, amount) {
  const date = dateFromIso(value);
  date.setUTCDate(date.getUTCDate() + amount);
  return date.toISOString().slice(0, 10);
}

function differenceInDays(value, origin) {
  return Math.round((dateFromIso(value) - dateFromIso(origin)) / 86400000);
}

function shortDate(value) {
  const [, month, day] = String(value).split('-');
  return `${day}/${month}`;
}

function exerciseText(exercise) {
  if (!exercise) return '';
  if (typeof exercise === 'string') {
    const durationMatch = exercise.match(/(\d+(?:[.,]\d+)?)\s*(?:phút|phut|minutes?|mins?)/i);
    const caloriesMatch = exercise.match(/(\d+(?:[.,]\d+)?)\s*kcal/i);
    if (durationMatch && !caloriesMatch) {
      const dur = Math.trunc(Number(durationMatch[1].replace(',', '.')));
      const estKcal = Math.round((3.5 * 3.5 * 60 / 200) * dur);
      return `${exercise} · ${estKcal} kcal`;
    }
    return exercise;
  }
  const details = [exercise.name || 'Vận động theo lộ trình'];
  if (exercise.duration_min) details.push(`${exercise.duration_min} phút`);
  let kcal = exercise.calories_kcal;
  if (!kcal && exercise.duration_min) {
    kcal = Math.round((3.5 * 3.5 * 60 / 200) * exercise.duration_min);
  }
  if (kcal) details.push(`${Number(kcal).toLocaleString()} kcal`);
  return details.join(' · ');
}

export default function PlanScreen({ navigation }) {
  const {Theme,dark,t}=usePreferences();
  const styles=makeStyles(Theme);
  const [status, setStatus] = useState('loading');
  const [plan, setPlan] = useState(null);
  const [errorMessage, setErrorMessage] = useState('');
  const [selectedDate, setSelectedDate] = useState(localToday());
  const [months,setMonths]=useState(3);
  const [count,setCount]=useState(6);
  const [targetWeight,setTargetWeight]=useState('');
  const [goalWeeks,setGoalWeeks]=useState('12');
  const [busy,setBusy]=useState(false);
  const [jobId,setJobId]=useState(null);
  async function startProgram(){
    if(busy||jobId)return;
    const execute=async()=>{setBusy(true);setErrorMessage('');try{
      const me=await api.me();const p=me.profile||{};
      if(!p.height_cm||!p.weight_kg)throw new Error('Vui lòng cập nhật hồ sơ sức khỏe trước.');
      const needsTarget=['LOSE_WEIGHT','GAIN_WEIGHT','GAIN_MUSCLE'].includes(p.goal);
      const target=Number(targetWeight.replace(',', '.'));const weeks=Number(goalWeeks);
      let accepted=false;
      if(needsTarget){
        if(!Number.isFinite(target)||target<20||target>300||!Number.isInteger(weeks)||weeks<1||weeks>52)throw new Error('Cần nhập cân nặng mục tiêu 20–300 kg và thời gian 1–52 tuần.');
        const risk=await api.assessGoalRisk({current_weight_kg:Number(p.weight_kg),target_weight_kg:target,goal_weeks:weeks,height_cm:Number(p.height_cm)});
        if(risk.blocked)throw new Error((risk.messages||[]).join(' ')||'Mục tiêu vượt ngưỡng an toàn.');
        if(risk.requires_acceptance){
          accepted=await new Promise(resolve=>Alert.alert('Rủi ro mục tiêu',(risk.messages||[]).join(' '),[{text:'Hủy',style:'cancel',onPress:()=>resolve(false)},{text:'Tôi chấp nhận rủi ro',onPress:()=>resolve(true)}],{cancelable:true,onDismiss:()=>resolve(false)}));
          if(!accepted)return;
        }
      }
      const replacing=plan?.status==='ACTIVE';
      const j=await api.generatePlan({height_cm:Number(p.height_cm),weight_kg:Number(p.weight_kg),duration_months:months,checkin_count:count,target_weight_kg:needsTarget?target:undefined,goal_weeks:needsTarget?weeks:undefined,accept_risk:accepted,confirm_recreate:replacing,expected_active_plan_id:replacing?plan.id:null});setJobId(j.job_id);
    }catch(e){setErrorMessage(e.userMessage||e.message)}finally{setBusy(false)}};
    if(plan?.status==='ACTIVE')Alert.alert('Tạo lộ trình mới','Lộ trình hiện tại tiếp tục chạy. Bản nháp chỉ thay thế sau khi Expert phê duyệt.',[{text:'Hủy',style:'cancel'},{text:'Xác nhận',onPress:execute}]);else await execute();
  }
  React.useEffect(()=>{if(!jobId)return;let cancelled=false;let timer;const poll=async()=>{try{const job=await api.generatePlanStatus(jobId);if(cancelled)return;if(job.status==='DONE'){setJobId(null);fetchPlan();}else if(job.status==='FAILED'){setErrorMessage(job.error_message||job.error||'Không thể tạo lộ trình.');setJobId(null);}else timer=setTimeout(poll,3500);}catch(e){if(!cancelled){setErrorMessage(e.userMessage||e.message);setJobId(null);}}};poll();return()=>{cancelled=true;clearTimeout(timer)}},[jobId]);

  const fetchPlan = useCallback(async () => {
    setStatus((current) => (current === 'success' ? 'refreshing' : 'loading'));
    setErrorMessage('');
    try {
      const data = await api.activePlan();
      setPlan(data);
      const start = data?.current_checkin?.start_date;
      const end = data?.current_checkin?.period_end;
      const today = localToday();
      setSelectedDate((current) => {
        if (start && end && current >= start && current <= end) return current;
        if (start && end && today >= start && today <= end) return today;
        return start || data?.start_date || today;
      });
      setStatus('success');
    } catch (error) {
      if (error.status === 404) {
        setPlan(null);
        setStatus('empty');
      } else {
        setErrorMessage(error.userMessage || 'Không thể tải lộ trình.');
        setStatus('error');
      }
    }
  }, []);

  useFocusEffect(useCallback(() => {
    fetchPlan();
  }, [fetchPlan]));

  const targetKcal = Number(plan?.daily_kcal_target || 0);
  const macros = useMemo(() => ({
    protein: Math.round((targetKcal * 0.25) / 4),
    carbs: Math.round((targetKcal * 0.50) / 4),
    fat: Math.round((targetKcal * 0.25) / 9),
  }), [targetKcal]);
  const actualDays = useMemo(() => {
    const templates = plan?.content?.days || [];
    const checkin = plan?.current_checkin;
    const origin = plan?.content?.schedule_version===1?plan?.start_date:(plan?.program?.started_at || plan?.start_date);
    if (!templates.length || !origin) return [];

    const progressByDate = new Map(
      (plan?.daily_progress || []).map((item) => [item.progress_date, item])
    );
    if (!checkin?.start_date || !checkin?.period_end) {
      return templates.map((template, index) => ({
        date: addDays(origin, index),
        dayNumber: index + 1,
        template,
        progress: null,
      }));
    }

    const count = Math.min(
      differenceInDays(checkin.period_end, checkin.start_date) + 1,
      30,
    );
    return Array.from({ length: Math.max(count, 0) }, (_, index) => {
      const date = addDays(checkin.start_date, index);
      const templateIndex = ((differenceInDays(date, origin) % templates.length) + templates.length) % templates.length;
      return {
        date,
        dayNumber: index + 1,
        template: templates[templateIndex],
        progress: progressByDate.get(date) || null,
      };
    });
  }, [plan]);
  const selected = actualDays.find((item) => item.date === selectedDate) || actualDays[0];
  const day = selected?.template;
  const checkedItems = new Set(selected?.progress?.checked_items || []);
  const today = localToday();

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar barStyle={dark?"light-content":"dark-content"} backgroundColor={Theme.colors.background} />
      <ScrollView
        contentContainerStyle={styles.container}
        showsVerticalScrollIndicator={false}
        refreshControl={<RefreshControl refreshing={status === 'refreshing'} onRefresh={fetchPlan} />}
      >
        <OfflineBanner />
        <View style={styles.header}>
          <View style={styles.headerIdentity}>
            <LogoMark size={36} />
            <View style={styles.headerText}>
              <Text style={styles.headerTitle}>Lộ trình Dinh dưỡng</Text>
              <Text style={styles.headerSub}>Kế hoạch ăn uống cá nhân hóa</Text>
            </View>
          </View>
          <TouchableOpacity onPress={fetchPlan} style={styles.refreshBtn} disabled={status === 'refreshing'}>
            <RefreshCw size={18} color={Theme.colors.accentStrong} />
          </TouchableOpacity>
        </View>

        <View style={{backgroundColor:Theme.colors.card,borderRadius:16,padding:16,marginBottom:16,gap:10}}>
          <Text style={styles.sectionTitle}>{t('Thiết lập lộ trình')}</Text><Text style={styles.progressHint}>{t('Thời lượng chương trình')} (1–12)</Text>
          <View style={{flexDirection:'row',alignItems:'center',justifyContent:'space-between'}}><TouchableOpacity onPress={()=>{const m=Math.max(1,months-1);setMonths(m);setCount(m*2)}}><Text style={styles.sectionTitle}>−</Text></TouchableOpacity><Text style={styles.sectionTitle}>{months} · {months*30} ngày</Text><TouchableOpacity onPress={()=>{const m=Math.min(12,months+1);setMonths(m);setCount(m*2)}}><Text style={styles.sectionTitle}>+</Text></TouchableOpacity></View>
          <Text style={styles.progressHint}>{t('Số đợt Check-in')} ({months}–{Math.floor(months*30/7)})</Text>
          <View style={{flexDirection:'row',alignItems:'center',justifyContent:'space-between'}}><TouchableOpacity onPress={()=>setCount(n=>Math.max(months,n-1))}><Text style={styles.sectionTitle}>−</Text></TouchableOpacity><Text style={styles.sectionTitle}>{count} đợt</Text><TouchableOpacity onPress={()=>setCount(n=>Math.min(Math.floor(months*30/7),n+1))}><Text style={styles.sectionTitle}>+</Text></TouchableOpacity></View>
          <Text style={styles.progressHint}>Mỗi đợt {Math.floor(months*30/count)}{months*30%count?'–'+Math.ceil(months*30/count):''} ngày (7–30 ngày).</Text>
          <Text style={styles.progressHint}>Mục tiêu cân nặng (bắt buộc với giảm cân, tăng cân hoặc tăng cơ)</Text>
          <TextInput accessibilityLabel="Cân nặng mục tiêu (kg)" keyboardType="decimal-pad" value={targetWeight} onChangeText={setTargetWeight} placeholder="Cân nặng mục tiêu (kg)" placeholderTextColor={Theme.colors.textMuted} style={{color:Theme.colors.text,borderWidth:1,borderColor:Theme.colors.border,borderRadius:10,padding:10}} />
          <TextInput accessibilityLabel="Thời gian mục tiêu (tuần)" keyboardType="number-pad" value={goalWeeks} onChangeText={setGoalWeeks} placeholder="Thời gian mục tiêu (tuần)" placeholderTextColor={Theme.colors.textMuted} style={{color:Theme.colors.text,borderWidth:1,borderColor:Theme.colors.border,borderRadius:10,padding:10}} />
          <Text style={styles.progressHint}>Mọi lộ trình AI đều chờ Expert duyệt trước khi áp dụng.</Text>
          <TouchableOpacity disabled={busy||!!jobId} onPress={startProgram} style={{padding:14,borderRadius:12,backgroundColor:Theme.colors.accentStrong,alignItems:'center'}}>{busy||jobId?<ActivityIndicator color="#FFFFFF"/>:<Text style={{color:'#FFFFFF',fontWeight:'800'}}>{t('Tạo lộ trình mới')}</Text>}</TouchableOpacity>
          {errorMessage?<Text style={{color:Theme.colors.danger}}>{errorMessage}</Text>:null}
        </View>
        {status === 'loading' ? <LoadingSkeleton rows={3} /> : null}
        {status === 'empty' ? (
          <EmptyState title="Chưa có lộ trình" message="Chọn thời gian và số đợt phía trên để bắt đầu." />
        ) : null}
        {status === 'error' && !plan ? <ErrorState message={errorMessage} onRetry={fetchPlan} /> : null}
        {status === 'error' && plan ? (
          <ErrorState message={`${errorMessage} Đang hiển thị dữ liệu đã tải trước đó.`} onRetry={fetchPlan} />
        ) : null}

        {plan?.pending_review ? <EmptyState title="Lộ trình đang chờ Expert duyệt" message="AI đã tạo bản nháp. Kéo xuống để kiểm tra trạng thái; lịch check-in chỉ mở sau khi được duyệt." /> : null}
        {plan && !plan.pending_review ? (
          <>
            <View style={styles.targetCard}>
              <View style={styles.targetHeader}>
                <Target size={24} color={Theme.colors.accentStrong} />
                <Text style={styles.targetLabel}>MỤC TIÊU HÀNG NGÀY</Text>
              </View>
              <View style={styles.targetValueRow}>
                <Text style={styles.targetValue}>{targetKcal.toLocaleString()}</Text>
                <Text style={styles.targetUnit}>kcal / ngày</Text>
              </View>
              <Text style={styles.targetHint}>Phiên bản lộ trình {plan.version} · {plan.start_date} đến {plan.end_date}</Text>
            </View>

            <TouchableOpacity style={styles.checkinButton} onPress={() => navigation.getParent()?.navigate('Checkin')} activeOpacity={0.8}>
              <CalendarCheck size={18} color={Theme.colors.accentStrong} />
              <View style={styles.checkinText}>
                <Text style={styles.checkinTitle}>Check-in tiến độ</Text>
                <Text style={styles.checkinSubtitle}>Xem hạn báo cáo và đề xuất cho kỳ hiện tại</Text>
              </View>
              <Text style={styles.checkinArrow}>›</Text>
            </TouchableOpacity>

            <Text style={styles.sectionTitle}>Phân bổ dinh dưỡng tham khảo</Text>
            <View style={styles.macrosGrid}>
              <MacroCard value={`${macros.protein}g`} label="Protein" color="#0284C7" />
              <MacroCard value={`${macros.carbs}g`} label="Carb" color="#CA8A04" />
              <MacroCard value={`${macros.fat}g`} label="Chất béo" color="#DC2626" />
            </View>

            {actualDays.length ? (
              <>
                <Text style={styles.sectionTitle}>Theo dõi Đợt {plan?.current_checkin?.period_number || 1}</Text>
                <Text style={styles.progressHint}>Thực đơn theo từng ngày trong đợt đã chọn.</Text>
                <ScrollView horizontal showsHorizontalScrollIndicator={false} contentContainerStyle={styles.dayRow}>
                  {actualDays.map((item) => {
                    const active = item.date === selected?.date;
                    const completed = item.progress?.checked_items?.length || 0;
                    return (
                      <TouchableOpacity
                        key={item.date}
                        style={[styles.dayChip, active && styles.dayChipActive]}
                        onPress={() => setSelectedDate(item.date)}
                      >
                        <Text style={[styles.dayChipText, active && styles.dayChipTextActive]}>
                          Ngày {item.dayNumber}
                        </Text>
                        <Text style={[styles.dayChipDate, active && styles.dayChipTextActive]}>
                          {shortDate(item.date)}{item.date === today ? ' · Hôm nay' : ''}
                        </Text>
                        <Text style={[styles.dayChipProgress, active && styles.dayChipTextActive]}>
                          {completed}/4 mục
                        </Text>
                      </TouchableOpacity>
                    );
                  })}
                </ScrollView>

                <View style={styles.scheduleCard}>
                  <View style={styles.scheduleHeader}>
                    <View style={styles.scheduleHeaderTitle}>
                      <Calendar size={17} color={Theme.colors.accentStrong} />
                      <Text style={styles.scheduleDate}>
                        Ngày {selected?.dayNumber} · {shortDate(selected?.date)}{selected?.date === today ? ' · Hôm nay' : ''}
                      </Text>
                    </View>
                    <Text style={styles.scheduleCount}>{checkedItems.size}/4 mục</Text>
                  </View>

                  {(day?.meals || []).slice(0, 3).map((meal, index) => {
                    const itemKey = `meal:${index}`;
                    const done = checkedItems.has(itemKey);
                    return (
                      <View key={`${meal.type}-${index}`} style={styles.scheduleRow}>
                        {done
                          ? <CheckCircle2 size={21} color={Theme.colors.accentStrong} />
                          : <Circle size={21} color={Theme.colors.borderStrong} />}
                        <View style={styles.scheduleIcon}>
                          <Utensils size={18} color={Theme.colors.accentStrong} />
                        </View>
                        <View style={styles.scheduleContent}>
                          <Text style={styles.mealType}>{meal.type || `Bữa ${index + 1}`}</Text>
                          <Text style={[styles.mealName, done && styles.itemDone]}>{meal.name}</Text>
                        </View>
                        <Text style={styles.mealKcal}>{Number(meal.kcal || 0).toLocaleString()} kcal</Text>
                      </View>
                    );
                  })}

                  {(plan.diary_snacks||[]).filter(item=>item.date===selected?.date).map(item=><View key={`snack-${item.id}`} style={styles.scheduleRow}><CheckCircle2 size={21} color={Theme.colors.accentStrong} /><View style={styles.scheduleContent}><Text style={styles.mealType}>Bữa phụ · Nhật ký</Text><Text style={styles.mealName}>{item.name}</Text></View><Text style={styles.mealKcal}>{Math.round(item.kcal)} kcal</Text></View>)}

                  {day?.exercise ? (
                    <View style={styles.exerciseRow}>
                      {checkedItems.has('exercise')
                        ? <CheckCircle2 size={21} color={Theme.colors.accentStrong} />
                        : <Circle size={21} color={Theme.colors.borderStrong} />}
                      <View style={styles.exerciseIcon}>
                        <Dumbbell size={19} color="#7C3AED" />
                      </View>
                      <View style={styles.exerciseContent}>
                        <Text style={styles.exerciseTitle}>Vận động</Text>
                        <Text style={[styles.exerciseText, checkedItems.has('exercise') && styles.itemDone]}>
                          {exerciseText(day.exercise)}
                        </Text>
                      </View>
                    </View>
                  ) : null}
                  <Text style={styles.readOnlyNote}>
                    App tự tick mục vận động sau khi đồng bộ đủ kcal. Các mục ăn uống được cập nhật trên Web.
                  </Text>
                </View>
              </>
            ) : (
              <EmptyState title="Lộ trình chưa có thực đơn" message="Dữ liệu lộ trình chưa đầy đủ. Vui lòng tạo lại trên web." />
            )}
          </>
        ) : null}
      </ScrollView>
    </SafeAreaView>
  );
}

function MacroCard({ value, label, color }) {
  const {Theme,dark,t}=usePreferences();
  const styles=makeStyles(Theme);
  return (
    <View style={[styles.macroCard, { borderLeftColor: color }]}>
      <Flame size={16} color={color} />
      <Text style={[styles.macroValue, { color }]}>{value}</Text>
      <Text style={styles.macroLabel}>{label}</Text>
    </View>
  );
}

const makeStyles = Theme => StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: 'transparent' },
  container: { padding: 20, paddingBottom: 40 },
  header: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', marginBottom: 20 },
  headerIdentity: { flexDirection: 'row', alignItems: 'center', flex: 1 },
  headerText: { marginLeft: 10, flex: 1 },
  headerTitle: { fontSize: 20, fontWeight: '800', color: Theme.colors.text },
  headerSub: { fontSize: 12, color: Theme.colors.textMuted, marginTop: 1 },
  refreshBtn: {
    width: 38, height: 38, borderRadius: 19, backgroundColor: Theme.colors.card,
    alignItems: 'center', justifyContent: 'center', borderWidth: 1, borderColor: Theme.colors.border,
  },
  targetCard: {
    backgroundColor: Theme.colors.card, borderRadius: Theme.radius.md,
    padding: 20, borderWidth: 1, borderColor: Theme.colors.border, marginBottom: 22,
  },
  targetHeader: { flexDirection: 'row', alignItems: 'center', marginBottom: 10 },
  targetLabel: { fontSize: 12, fontWeight: '800', color: Theme.colors.accentStrong, marginLeft: 8 },
  targetValueRow: { flexDirection: 'row', alignItems: 'baseline' },
  targetValue: { fontSize: 36, fontWeight: '900', color: Theme.colors.text },
  targetUnit: { fontSize: 15, fontWeight: '600', color: Theme.colors.textMuted, marginLeft: 8 },
  targetHint: { fontSize: 11, color: Theme.colors.textMuted, marginTop: 8 },
  checkinButton: { flexDirection: 'row', alignItems: 'center', backgroundColor: Theme.colors.accentSoft, borderWidth: 1, borderColor: '#10B98145', borderRadius: Theme.radius.md, padding: 14, marginTop: -10, marginBottom: 22 },
  checkinText: { flex: 1, marginLeft: 9 },
  checkinTitle: { color: Theme.colors.accentStrong, fontSize: 13, fontWeight: '900' },
  checkinSubtitle: { color: Theme.colors.textSecondary, fontSize: 10, marginTop: 2 },
  checkinArrow: { color: Theme.colors.accentStrong, fontSize: 24, fontWeight: '700' },
  sectionTitle: { fontSize: 15, fontWeight: '800', color: Theme.colors.text, marginBottom: 12 },
  macrosGrid: { flexDirection: 'row', justifyContent: 'space-between', marginBottom: 24 },
  macroCard: {
    width: '31%', backgroundColor: Theme.colors.card, borderRadius: Theme.radius.sm,
    padding: 12, borderWidth: 1, borderColor: Theme.colors.border, borderLeftWidth: 4,
  },
  macroValue: { fontSize: 18, fontWeight: '900', marginTop: 7 },
  macroLabel: { fontSize: 11, color: Theme.colors.textMuted, marginTop: 2 },
  progressHint: { color: Theme.colors.textMuted, fontSize: 11, lineHeight: 16, marginTop: -7, marginBottom: 10 },
  dayRow: { gap: 8, paddingBottom: 14 },
  dayChip: {
    width: 108, alignItems: 'center', paddingHorizontal: 10, paddingVertical: 10,
    backgroundColor: Theme.colors.card, borderWidth: 1, borderColor: Theme.colors.border,
    borderRadius: Theme.radius.md,
  },
  dayChipActive: { backgroundColor: Theme.colors.accentStrong, borderColor: Theme.colors.accentStrong },
  dayChipText: { color: Theme.colors.text, fontSize: 12, fontWeight: '900' },
  dayChipDate: { color: Theme.colors.textMuted, fontSize: 10, fontWeight: '700', marginTop: 3 },
  dayChipProgress: { color: Theme.colors.textMuted, fontSize: 10, marginTop: 3 },
  dayChipTextActive: { color: '#FFFFFF' },
  scheduleCard: {
    backgroundColor: Theme.colors.card, borderRadius: Theme.radius.md,
    padding: 16, borderWidth: 1, borderColor: Theme.colors.border,
  },
  scheduleHeader: { flexDirection: 'row', alignItems: 'center', justifyContent: 'space-between', paddingBottom: 10, borderBottomWidth: 1, borderBottomColor: Theme.colors.border },
  scheduleHeaderTitle: { flexDirection: 'row', alignItems: 'center', flex: 1 },
  scheduleDate: { color: Theme.colors.text, fontSize: 13, fontWeight: '900', marginLeft: 7 },
  scheduleCount: { color: Theme.colors.accentStrong, backgroundColor: Theme.colors.accentSoft, borderRadius: Theme.radius.full, paddingHorizontal: 8, paddingVertical: 5, fontSize: 10, fontWeight: '900' },
  scheduleRow: { flexDirection: 'row', alignItems: 'center', paddingVertical: 12, borderBottomWidth: 1, borderBottomColor: Theme.colors.border },
  scheduleIcon: { width: 38, height: 38, borderRadius: 19, alignItems: 'center', justifyContent: 'center', backgroundColor: Theme.colors.accentSoft, marginLeft: 9 },
  scheduleContent: { flex: 1, marginLeft: 10 },
  mealType: { color: Theme.colors.accentStrong, fontSize: 11, fontWeight: '800', textTransform: 'uppercase' },
  mealName: { color: Theme.colors.text, fontSize: 13, fontWeight: '700', marginTop: 2 },
  mealKcal: { color: Theme.colors.textSecondary, fontSize: 12, fontWeight: '800', marginLeft: 8 },
  exerciseRow: { flexDirection: 'row', alignItems: 'center', paddingTop: 14 },
  exerciseIcon: { width: 38, height: 38, borderRadius: 19, alignItems: 'center', justifyContent: 'center', backgroundColor: '#EDE9FE', marginLeft: 9 },
  exerciseContent: { flex: 1, marginLeft: 10 },
  exerciseTitle: { color: '#7C3AED', fontSize: 12, fontWeight: '800' },
  exerciseText: { color: Theme.colors.textSecondary, fontSize: 13, lineHeight: 19, marginTop: 3 },
  itemDone: { textDecorationLine: 'line-through', color: Theme.colors.textMuted },
  readOnlyNote: { color: Theme.colors.textMuted, fontSize: 10, lineHeight: 16, marginTop: 15, paddingTop: 12, borderTopWidth: 1, borderTopColor: Theme.colors.border },
});
