import React, { useCallback, useState } from 'react';
import {
  Alert, RefreshControl, ScrollView, StatusBar, StyleSheet,
  Text, TouchableOpacity, View,
} from 'react-native';
import { SafeAreaView } from 'react-native-safe-area-context';
import { useFocusEffect } from '@react-navigation/native';
import {
  Bell, BookOpenText, CalendarCheck, Camera, LogOut, Sparkles, UtensilsCrossed,
} from 'lucide-react-native';

import { usePreferences } from '../context/PreferencesContext';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';
import { ErrorState, LoadingSkeleton } from '../components/AsyncState';
import { OfflineBanner } from '../components/OfflineBanner';
import { LogoMark } from '../components/Logo';

export default function HomeScreen({ navigation }) {
  const {Theme,dark,t}=usePreferences();
  const styles=makeStyles(Theme);
  const { signOut } = useAuth();
  const [dataStatus, setDataStatus] = useState('loading');
  const [dataError, setDataError] = useState('');
  const [userData, setUserData] = useState(null);
  const [summary, setSummary] = useState(null);
  const [unreadCount, setUnreadCount] = useState(0);

  const loadDashboard = useCallback(async () => {
    setDataStatus((current) => (current === 'success' ? 'refreshing' : 'loading'));
    setDataError('');
    try {
      const [me, rows, notifications] = await Promise.all([
        api.me(),
        api.dailySummary(1),
        api.notifications(20).catch(() => []),
      ]);
      const today = rows?.[rows.length - 1] || null;
      setUserData(me);
      setSummary(today);
      setUnreadCount(notifications.filter((item) => !item.is_read).length);
      setDataStatus('success');
    } catch (error) {
      setDataError(error.userMessage || 'Không thể tải dữ liệu tổng quan.');
      setDataStatus('error');
    }
  }, []);

  useFocusEffect(useCallback(() => {
    loadDashboard();
  }, [loadDashboard]));

  const handleLogout = () => {
    Alert.alert('Đăng xuất', 'Bạn có muốn đăng xuất không?', [
      { text: 'Huỷ', style: 'cancel' },
      { text: 'Đăng xuất', style: 'destructive', onPress: signOut },
    ]);
  };

  const openRootScreen = (name) => navigation.getParent()?.navigate(name);
  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar barStyle={dark?"light-content":"dark-content"} backgroundColor={Theme.colors.background} />
      <ScrollView
        contentContainerStyle={styles.container}
        showsVerticalScrollIndicator={false}
        refreshControl={<RefreshControl refreshing={dataStatus === 'refreshing'} onRefresh={loadDashboard} />}
      >
        <OfflineBanner />
        <View style={styles.header}>
          <View style={styles.identity}>
            <LogoMark size={36} />
            <View style={styles.identityText}>
              <Text style={styles.headerTitle}>HealthyRoute</Text>
              <Text style={styles.headerEmail}>{userData?.email || 'Tổng quan hôm nay'}</Text>
            </View>
          </View>
        </View>

        {dataStatus === 'loading' && !userData ? <LoadingSkeleton rows={1} /> : null}
        {dataStatus === 'error' && !userData ? <ErrorState message={dataError} onRetry={loadDashboard} /> : null}
        {dataStatus === 'error' && userData ? (
          <ErrorState message={`${dataError} Số liệu bên dưới có thể là dữ liệu cũ.`} onRetry={loadDashboard} />
        ) : null}

        {summary ? (
          <>
          <View style={styles.targetCard}><Text style={styles.targetLabel}>{t("Mục tiêu cần nạp")}</Text><Text style={styles.targetValue}>{Math.round(Number(summary.daily_calorie_target || userData?.profile?.daily_calorie_target || 0)).toLocaleString()} kcal</Text></View>
          <View style={styles.summaryCard}>
            <SummaryMetric label={t("Đã nạp")} value={summary.kcal_intake} color="#F97316" />
            <View style={styles.verticalDivider} />
            <SummaryMetric label={t("Đã tiêu hao")} value={summary.kcal_burned} color="#0284C7" />
            <View style={styles.verticalDivider} />
            <SummaryMetric label={t("Còn lại")} value={summary.kcal_remaining} color={Theme.colors.accent} />
          </View>
          </>
        ) : null}

        <Text style={styles.quickTitle}>{t("Truy cập nhanh")}</Text>
        <View style={styles.quickGrid}>
          <QuickAction icon={BookOpenText} label={t("Lộ trình")} onPress={() => navigation.navigate('TabPlan')} />
          <QuickAction icon={CalendarCheck} label="Check-in" onPress={() => openRootScreen('Checkin')} />
          <QuickAction icon={Bell} label={t("Thông báo")} badge={unreadCount} onPress={() => openRootScreen('Notifications')} />
          <QuickAction icon={BookOpenText} label={t("Kho bài viết")} onPress={() => navigation.navigate('TabExplore')} />
        </View>

        <TouchableOpacity style={styles.aiBanner} onPress={() => navigation.navigate('TabJournal')} activeOpacity={0.85}>
          <View style={styles.aiIcon}><UtensilsCrossed size={24} color="#FFFFFF" /></View>
          <View style={styles.aiContent}>
            <Text style={styles.aiTitle}>{t('Nhật ký hằng ngày')}</Text>
            <Text style={styles.aiSubtitle}>{t('Ghi lại bữa ăn và theo dõi sức khỏe')}</Text>
          </View>
        </TouchableOpacity>

        <TouchableOpacity style={styles.aiBanner} onPress={() => navigation.navigate('TabFoodScan')} activeOpacity={0.85}>
          <View style={styles.aiIcon}><Camera size={24} color="#FFFFFF" /></View>
          <View style={styles.aiContent}>
            <View style={styles.inlineRow}>
              <Sparkles size={14} color={Theme.colors.accentStrong} />
              <Text style={styles.aiTitle}>{t("Phân tích món ăn")}</Text>
            </View>
            <Text style={styles.aiSubtitle}>Chụp ảnh món ăn để ước tính năng lượng và dinh dưỡng</Text>
          </View>
        </TouchableOpacity>

        <TouchableOpacity onPress={handleLogout} style={styles.logoutButton}>
          <LogOut size={15} color={Theme.colors.danger} />
          <Text style={styles.logoutText}>{t("Đăng xuất")}</Text>
        </TouchableOpacity>
      </ScrollView>
    </SafeAreaView>
  );
}

function SummaryMetric({ label, value, color }) {
  const {Theme,dark,t}=usePreferences();
  const styles=makeStyles(Theme);
  return (
    <View style={styles.summaryMetric}>
      <Text style={styles.summaryLabel}>{label}</Text>
      <Text style={[styles.summaryValue, { color }]}>{Math.round(Number(value || 0)).toLocaleString()}</Text>
      <Text style={styles.summaryUnit}>kcal</Text>
    </View>
  );
}

function QuickAction({ icon: Icon, label, onPress, badge = 0 }) {
  const {Theme,dark,t}=usePreferences();
  const styles=makeStyles(Theme);
  return (
    <TouchableOpacity style={styles.quickAction} onPress={onPress} activeOpacity={0.8}>
      <View style={styles.quickIcon}>
        <Icon size={20} color={Theme.colors.accentStrong} />
        {badge ? <View style={styles.quickBadge}><Text style={styles.quickBadgeText}>{badge > 9 ? '9+' : badge}</Text></View> : null}
      </View>
      <Text style={styles.quickLabel}>{label}</Text>
    </TouchableOpacity>
  );
}

const makeStyles = Theme => StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: 'transparent' },
  container: { padding: 20, paddingBottom: 40 },
  header: { flexDirection: 'row', justifyContent: 'space-between', alignItems: 'center', marginBottom: 18 },
  identity: { flexDirection: 'row', alignItems: 'center', flex: 1 },
  identityText: { marginLeft: 10, flex: 1 },
  headerTitle: { fontSize: 25, fontWeight: '900', color: Theme.colors.text },
  headerEmail: { color: Theme.colors.textMuted, fontSize: 12, marginTop: 2 },
  targetCard: { backgroundColor: Theme.colors.accentStrong, padding: 20, borderRadius: Theme.radius.lg, marginBottom: 12 },
  targetLabel: { color: '#FFFFFF', fontSize: 14, fontWeight: '700' },
  targetValue: { color: '#FFFFFF', fontSize: 30, fontWeight: '900', marginTop: 6 },
  summaryCard: { flexDirection: 'row', backgroundColor: Theme.colors.card, borderRadius: Theme.radius.md, borderWidth: 1, borderColor: Theme.colors.border, padding: 14, marginBottom: 16 },
  summaryMetric: { flex: 1, alignItems: 'center' },
  summaryLabel: { color: Theme.colors.textMuted, fontSize: 10, fontWeight: '700' },
  summaryValue: { fontSize: 18, fontWeight: '900', marginTop: 4 },
  summaryUnit: { color: Theme.colors.textMuted, fontSize: 10 },
  quickTitle: { color: Theme.colors.text, fontSize: 14, fontWeight: '900', marginBottom: 9 },
  quickGrid: { flexDirection: 'row', gap: 8, marginBottom: 16 },
  quickAction: { flex: 1, alignItems: 'center', backgroundColor: Theme.colors.card, borderWidth: 1, borderColor: Theme.colors.border, borderRadius: Theme.radius.md, paddingVertical: 12, paddingHorizontal: 3 },
  quickIcon: { width: 38, height: 38, borderRadius: 19, backgroundColor: Theme.colors.accentSoft, alignItems: 'center', justifyContent: 'center' },
  quickBadge: { position: 'absolute', right: -5, top: -5, minWidth: 17, height: 17, borderRadius: 9, backgroundColor: Theme.colors.danger, alignItems: 'center', justifyContent: 'center', paddingHorizontal: 3 },
  quickBadgeText: { color: '#FFFFFF', fontSize: 9, fontWeight: '900' },
  quickLabel: { color: Theme.colors.textSecondary, fontSize: 10, fontWeight: '800', marginTop: 7, textAlign: 'center' },
  verticalDivider: { width: 1, height: 38, backgroundColor: Theme.colors.border },
  aiBanner: { flexDirection: 'row', alignItems: 'center', backgroundColor: '#10B98112', borderRadius: Theme.radius.md, padding: 16, marginBottom: 16, borderWidth: 1, borderColor: '#10B98135' },
  aiIcon: { width: 46, height: 46, borderRadius: 23, backgroundColor: Theme.colors.accentStrong, alignItems: 'center', justifyContent: 'center' },
  aiContent: { flex: 1, marginLeft: 12 },
  aiTitle: { color: Theme.colors.text, fontSize: 16, fontWeight: '800', marginLeft: 5 },
  aiSubtitle: { color: Theme.colors.textSecondary, fontSize: 12, marginTop: 3 },
  inlineRow: { flexDirection: 'row', alignItems: 'center' },
  logoutButton: { flexDirection: 'row', gap: 6, alignItems: 'center', alignSelf: 'flex-end', padding: 10 },
  logoutText: { color: Theme.colors.danger, fontSize: 13, fontWeight: '700' },
});
