import React, { useCallback, useRef, useState } from 'react';
import { ActivityIndicator, Alert, StyleSheet, Text, TextInput, TouchableOpacity, View } from 'react-native';
import { useFocusEffect } from '@react-navigation/native';
import { Pedometer, Accelerometer } from 'expo-sensors';
import AsyncStorage from '@react-native-async-storage/async-storage';
import { Footprints } from 'lucide-react-native';
import { usePreferences } from '../context/PreferencesContext';
import { api } from '../services/api';

const MAX_STEPS = 100000;
const bounded = n => Math.max(0, Math.min(MAX_STEPS, Math.floor(Number(n) || 0)));
const dayKey = () => new Intl.DateTimeFormat('sv-SE', { timeZone: 'Asia/Ho_Chi_Minh' }).format(new Date());

// Only this Journal panel owns the sensors. No permission prompt or sensor subscription on Home.
export default function StepsPanel({ date, today, historicalRows = [], onSaved }) {
  const { Theme, t, lang } = usePreferences();
  const styles = makeStyles(Theme);
  const [steps, setSteps] = useState(0);
  const [remote, setRemote] = useState(null);
  const [status, setStatus] = useState('');
  const [sensor, setSensor] = useState('');
  const [manual, setManual] = useState('');
  const [ready, setReady] = useState(false);
  const [busy, setBusy] = useState(false);
  const [enabled, setEnabled] = useState(false);
  const [loadVersion, setLoadVersion] = useState(0);
  const requestGeneration = useRef(0);
  const [sensorSession, setSensorSession] = useState(0);
  const countRef = useRef(0);
  const cacheRef = useRef(null);
  const activeRef = useRef(false);
  const busyRef = useRef(false);
  const current = date === today;
  const format = n => Number(n || 0).toLocaleString(lang === 'zh' ? 'zh-CN' : lang === 'en' ? 'en-US' : 'vi-VN');

  const update = useCallback(n => {
    const value = bounded(n);
    countRef.current = value;
    setSteps(value);
    if (cacheRef.current) AsyncStorage.setItem(cacheRef.current, String(value)).catch(() => {});
  }, []);

  useFocusEffect(useCallback(() => {
    if (!current) return undefined;
    let alive = true;
    activeRef.current = true;
    requestGeneration.current += 1;
    setReady(false);
    setBusy(busyRef.current);
    setEnabled(false);
    setSensor('');
    setStatus('');
    setRemote(null);
    setManual('');
    cacheRef.current = null;
    countRef.current = 0;
    setSteps(0);
    (async () => {
      try {
        const me = await api.me();
        const key = `nutrismart:steps:${me.id ?? me.email}:${dayKey()}`;
        const [saved, synced] = await Promise.all([AsyncStorage.getItem(key).catch(() => null), api.todayActivity()]);
        if (!alive) return;
        cacheRef.current = key;
        update(Math.max(bounded(saved), bounded(synced.steps)));
        setRemote(synced);
        setReady(true);
      } catch (e) {
        if (alive) setStatus(e.userMessage || 'Không tải được dữ liệu bước chân.');
      }
    })();
    return () => { alive = false; activeRef.current = false; requestGeneration.current += 1; };
  }, [current, update, loadVersion]));

  useFocusEffect(useCallback(() => {
    if (!current || !ready || !enabled) return undefined;
    let alive = true, subscription, peak = false, lastStep = Date.now();
    const startDay = dayKey();
    const base = countRef.current;
    const accept = n => {
      if (!alive) return;
      if (dayKey() !== startDay) { setEnabled(false); setSensor('Đã sang ngày mới. Mở lại Nhật ký để tiếp tục.'); return; }
      update(n);
    };
    (async () => {
      try {
        if (await Pedometer.isAvailableAsync()) {
          const permission = await Pedometer.requestPermissionsAsync();
          if (!alive) return;
          if (!permission.granted) { setSensor('Chưa cấp quyền cảm biến.'); setEnabled(false); return; }
          subscription = Pedometer.watchStepCount(({ steps: delta }) => accept(base + Number(delta || 0)));
          setSensor('Cảm biến bước chân');
          return;
        }
        if (!alive) return;
        // Fallback estimates only; never label accelerometer data as exact.
        Accelerometer.setUpdateInterval(100);
        subscription = Accelerometer.addListener(({ x, y, z }) => {
          const magnitude = Math.sqrt(x*x + y*y + z*z), now = Date.now();
          if (magnitude > 1.28 && !peak && now - lastStep > 300) { peak = true; lastStep = now; accept(countRef.current + 1); }
          else if (magnitude < 1.1) peak = false;
        });
        setSensor('Ước tính bằng gia tốc kế');
      } catch { if (alive) { setSensor('Thiết bị không hỗ trợ cảm biến.'); setEnabled(false); } }
    })();
    return () => { alive = false; subscription?.remove(); };
  }, [current, ready, enabled, sensorSession, update]));

  async function sync(value, replace = false) {
    if (!ready || busyRef.current || !current) return;
    if (!cacheRef.current?.endsWith(':' + dayKey())) { setEnabled(false); setLoadVersion(n=>n+1); return; }
    const generation = requestGeneration.current;
    busyRef.current = true; setBusy(true); setStatus('');
    // Pause so a late sensor event cannot overwrite a manually corrected count.
    setEnabled(false);
    try {
      const result = await api.syncActivity({ steps: bounded(value), replace });
      if (!activeRef.current || generation !== requestGeneration.current) return;
      update(result.steps); setRemote(result); setManual('');
      setStatus('Đã đồng bộ bước chân.');
      await onSaved?.('Đã cập nhật nhật ký bước chân.');
    } catch (e) { if (activeRef.current && generation === requestGeneration.current) setStatus(e.userMessage || 'Chưa thể đồng bộ. Vui lòng thử lại.'); }
    finally { busyRef.current = false; if (activeRef.current) setBusy(false); }
  }

  const manualValue = Number(manual);
  const validManual = /^\d+$/.test(manual.trim()) && Number.isInteger(manualValue) && manualValue >= 0 && manualValue <= MAX_STEPS;
  const exercise = remote?.plan_exercise;
  const historic = historicalRows.filter(r => Number(r.steps) > 0 && (r.source_type === 'MOBILE' || r.source_type == null));
  if (!current) return <View style={styles.card}><Text style={styles.title}>{t('Bước chân')}</Text><Text style={styles.value}>{format(historic.reduce((n,r) => n+Number(r.steps||0),0))}</Text><Text style={styles.note}>{t('Chỉ cập nhật bước chân của ngày hôm nay.')}</Text></View>;
  return <>
    <View style={styles.card}>
      <Footprints size={30} color={Theme.colors.accent}/>
      <Text style={styles.title}>{t('Bước chân hôm nay')}</Text>
      <Text style={styles.value}>{format(steps)}</Text>
      <Text style={styles.note}>{t('Đã đồng bộ')}: {format(remote?.steps)} · {format(remote?.calories_burned)} kcal · {format(remote?.distance_km)} km</Text>
      <Text style={styles.note}>{t('Cảm biến chỉ hoạt động khi mở mục Bước chân. Có thể nhập số bước thủ công.')}</Text>
      <TouchableOpacity style={styles.secondary} disabled={!ready || busy} onPress={() => { setSensorSession(v => v+1); setEnabled(v => !v); }}><Text style={styles.secondaryText}>{t(enabled?'Dừng đếm bước':'Bật đếm bước')}</Text></TouchableOpacity>
      {sensor ? <Text style={styles.note}>{t(sensor)}</Text> : null}
      <TouchableOpacity style={[styles.button,(!ready||busy)&&styles.disabled]} disabled={!ready||busy} onPress={() => sync(countRef.current)}>{busy?<ActivityIndicator color="#FFF"/>:<Text style={styles.buttonText}>{t('Đồng bộ ngay')}</Text>}</TouchableOpacity>
      {status ? <Text accessibilityLiveRegion="polite" style={styles.note}>{t(status)}</Text> : null}
      {!ready && status ? <TouchableOpacity style={styles.secondary} onPress={()=>setLoadVersion(v=>v+1)}><Text style={styles.secondaryText}>{t('Thử lại')}</Text></TouchableOpacity>:null}
    </View>
    <View style={styles.card}>
      <Text style={styles.title}>{t('Cập nhật bước chân')}</Text>
      <TextInput accessibilityLabel={t('Số bước chân')} keyboardType="number-pad" style={styles.input} placeholderTextColor={Theme.colors.textMuted} placeholder="0 – 100000" value={manual} onChangeText={setManual} maxLength={6}/>
      <TouchableOpacity style={[styles.button,(!ready||busy||!validManual)&&styles.disabled]} disabled={!ready||busy||!validManual} onPress={() => Alert.alert(t('Xác nhận'), t('Thay thế số bước đã lưu hôm nay?'), [{text:t('Hủy'),style:'cancel'},{text:t('Lưu'),onPress:()=>sync(manualValue,true)}])}><Text style={styles.buttonText}>{t('Lưu')}</Text></TouchableOpacity>
    </View>
    {exercise ? <View style={styles.card}><Text style={styles.title}>{t('Mục tiêu vận động')}</Text><Text style={styles.note}>{exercise.exercise_name} · {format(exercise.actual_kcal)} / {format(exercise.required_kcal)} kcal</Text><Text style={styles.note}>{exercise.checked?t('Đã hoàn thành'):`${t('Còn lại')}: ${format(exercise.remaining_kcal)} kcal`}</Text></View>:null}
  </>;
}
const makeStyles = Theme => StyleSheet.create({
  card:{backgroundColor:Theme.colors.card,borderColor:Theme.colors.border,borderWidth:1,borderRadius:16,padding:16,marginBottom:14,gap:10},
  title:{color:Theme.colors.text,fontSize:16,fontWeight:'800'},value:{color:Theme.colors.text,fontSize:38,fontWeight:'900'},note:{color:Theme.colors.textSecondary,fontSize:13,lineHeight:19},
  input:{backgroundColor:Theme.colors.cardSecondary,borderColor:Theme.colors.border,borderWidth:1,borderRadius:10,padding:12,color:Theme.colors.text},
  button:{backgroundColor:Theme.colors.accentStrong,borderRadius:10,minHeight:46,alignItems:'center',justifyContent:'center'},buttonText:{color:'#FFF',fontWeight:'800'},
  secondary:{borderColor:Theme.colors.borderStrong,borderWidth:1,borderRadius:10,minHeight:44,alignItems:'center',justifyContent:'center'},secondaryText:{color:Theme.colors.text,fontWeight:'700'},disabled:{opacity:.5},
});
