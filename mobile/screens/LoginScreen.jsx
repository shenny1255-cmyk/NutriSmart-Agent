import React, { useEffect, useState } from 'react';
import {
  StyleSheet, Text, View, TextInput, TouchableOpacity,
  SafeAreaView, StatusBar, KeyboardAvoidingView, Platform,
  ActivityIndicator, ScrollView,
} from 'react-native';
import { Mail, Lock, AlertCircle, Eye, EyeOff } from 'lucide-react-native';
import { usePreferences } from '../context/PreferencesContext';
import { LogoMark } from '../components/Logo';
import { api } from '../services/api';
import { useAuth } from '../context/AuthContext';

const EMAIL_PATTERN = /^[^\s@]+@[^\s@]+\.[^\s@]+$/;

export default function LoginScreen() {
  const {Theme,dark,t}=usePreferences();
  const styles=makeStyles(Theme);
  const { signIn, sessionNotice, clearSessionNotice } = useAuth();
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [showPassword, setShowPassword] = useState(false);

  const [emailFocused, setEmailFocused] = useState(false);
  const [passwordFocused, setPasswordFocused] = useState(false);

  useEffect(() => {
    if (sessionNotice) setError(sessionNotice);
  }, [sessionNotice]);

  const handleLogin = async () => {
    const normalizedEmail = email.trim().toLowerCase();
    if (!normalizedEmail || !password) {
      setError('Vui lòng nhập email và mật khẩu');
      return;
    }
    if (!EMAIL_PATTERN.test(normalizedEmail)) {
      setError('Email chưa đúng định dạng');
      return;
    }

    setLoading(true);
    setError('');

    try {
      const response = await api.login(normalizedEmail, password);
      const token = response?.access_token;
      if (token) {
        await signIn(token);
      } else {
        setError('Máy chủ không trả về phiên đăng nhập hợp lệ');
      }
    } catch (err) {
      setError(err.userMessage || 'Không thể đăng nhập. Vui lòng thử lại.');
    } finally {
      setLoading(false);
    }
  };

  return (
    <SafeAreaView style={styles.safeArea}>
      <StatusBar barStyle={dark?"light-content":"dark-content"} backgroundColor={Theme.colors.background} />
      <ScrollView
        contentContainerStyle={styles.scrollContainer}
        keyboardShouldPersistTaps="handled"
        showsVerticalScrollIndicator={false}
        automaticallyAdjustKeyboardInsets={true}
        style={styles.flex}
      >
        <View style={styles.container}>

          {/* Logo & Title */}
          <View style={styles.logoArea}>
            <View style={styles.logoCircle}>
              <LogoMark size={52} />
            </View>
            <Text style={styles.appName}>
              Healthy<Text style={styles.appNameHighlight}>Route</Text>
            </Text>
            <Text style={styles.appSubtitle}>Trợ lý dinh dưỡng thông minh</Text>
          </View>

          {/* Form Card */}
          <View style={styles.card}>
            <Text style={styles.cardTitle}>Đăng nhập</Text>

            <Text style={styles.label}>Email</Text>
            <View style={[styles.inputContainer, emailFocused && styles.inputContainerFocused]}>
              <Mail size={18} color={emailFocused ? Theme.colors.accentStrong : Theme.colors.textMuted} style={styles.inputIcon} />
              <TextInput
                style={styles.input}
                value={email}
                onChangeText={(value) => {
                  setEmail(value);
                  if (error) setError('');
                  if (sessionNotice) clearSessionNotice();
                }}
                placeholder="example@email.com"
                placeholderTextColor={Theme.colors.textMuted}
                autoCapitalize="none"
                keyboardType="email-address"
                autoCorrect={false}
                onFocus={() => setEmailFocused(true)}
                onBlur={() => setEmailFocused(false)}
              />
            </View>

            <Text style={styles.label}>Mật khẩu</Text>
            <View style={[styles.inputContainer, passwordFocused && styles.inputContainerFocused]}>
              <Lock size={18} color={passwordFocused ? Theme.colors.accentStrong : Theme.colors.textMuted} style={styles.inputIcon} />
              <TextInput
                style={styles.input}
                value={password}
                onChangeText={(value) => {
                  setPassword(value);
                  if (error) setError('');
                  if (sessionNotice) clearSessionNotice();
                }}
                placeholder="Nhập mật khẩu"
                placeholderTextColor={Theme.colors.textMuted}
                secureTextEntry={!showPassword}
                autoCapitalize="none"
                returnKeyType="done"
                onSubmitEditing={handleLogin}
                onFocus={() => setPasswordFocused(true)}
                onBlur={() => setPasswordFocused(false)}
              />
              <TouchableOpacity
                onPress={() => setShowPassword((value) => !value)}
                style={styles.eyeButton}
                accessibilityRole="button"
                accessibilityLabel={showPassword ? 'Ẩn mật khẩu' : 'Hiện mật khẩu'}
              >
                {showPassword
                  ? <EyeOff size={19} color={Theme.colors.textMuted} />
                  : <Eye size={19} color={Theme.colors.textMuted} />}
              </TouchableOpacity>
            </View>

            {error !== '' && (
              <View style={styles.errorBox}>
                <AlertCircle size={18} color={Theme.colors.danger} style={styles.errorIcon} />
                <Text style={styles.errorText}>{error}</Text>
              </View>
            )}

            <TouchableOpacity
              style={[styles.loginBtn, loading && styles.loginBtnDisabled]}
              onPress={handleLogin}
              disabled={loading}
              activeOpacity={0.8}
            >
              {loading ? (
                <ActivityIndicator color="#FFFFFF" />
              ) : (
                <Text style={styles.loginBtnText}>Đăng nhập</Text>
              )}
            </TouchableOpacity>
          </View>

          <Text style={styles.footerNote}>
            Tài khoản được tạo trên Web HealthyRoute
          </Text>
        </View>
      </ScrollView>
    </SafeAreaView>
  );
}

const makeStyles = Theme => StyleSheet.create({
  safeArea: { flex: 1, backgroundColor: 'transparent' },
  flex: { flex: 1 },
  scrollContainer: {
    flexGrow: 1,
    justifyContent: 'center',
  },
  container: {
    paddingHorizontal: 24,
    paddingVertical: 32,
  },
  logoArea: { alignItems: 'center', marginBottom: 36 },
  logoCircle: {
    width: 80,
    height: 80,
    borderRadius: 40,
    backgroundColor: Theme.colors.accentSoft,
    alignItems: 'center',
    justifyContent: 'center',
    marginBottom: 14,
    borderWidth: 1,
    borderColor: 'rgba(16, 185, 129, 0.2)',
    shadowColor: Theme.colors.accent,
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.1,
    shadowRadius: 8,
    elevation: 2,
  },
  logoEmoji: { fontSize: 38 },
  appName: {
    fontSize: 32,
    fontWeight: '800',
    color: Theme.colors.text,
    letterSpacing: -0.5,
  },
  appNameHighlight: {
    color: Theme.colors.accentStrong,
  },
  appSubtitle: {
    fontSize: 14,
    color: Theme.colors.textMuted,
    marginTop: 6,
    fontWeight: '500',
  },

  card: {
    backgroundColor: Theme.colors.card,
    borderRadius: Theme.radius.md,
    padding: 24,
    borderWidth: 1,
    borderColor: Theme.colors.border,
    shadowColor: '#10b981',
    shadowOffset: { width: 0, height: 8 },
    shadowOpacity: 0.06,
    shadowRadius: 16,
    elevation: 3,
  },
  cardTitle: {
    fontSize: 20,
    fontWeight: '700',
    color: Theme.colors.text,
    marginBottom: 18,
    textAlign: 'center',
  },
  label: {
    fontSize: 13,
    fontWeight: '600',
    color: Theme.colors.textSecondary,
    marginBottom: 6,
    marginTop: 12,
  },
  inputContainer: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: '#FFFFFF',
    borderRadius: Theme.radius.sm,
    borderWidth: 1,
    borderColor: Theme.colors.border,
    paddingHorizontal: 12,
    height: 48,
  },
  inputContainerFocused: {
    borderColor: Theme.colors.accentStrong,
  },
  inputIcon: {
    marginRight: 10,
  },
  input: {
    flex: 1,
    color: Theme.colors.text,
    fontSize: 15,
    height: '100%',
  },
  eyeButton: { padding: 8, marginRight: -6 },
  errorBox: {
    flexDirection: 'row',
    alignItems: 'center',
    backgroundColor: Theme.colors.dangerSoft,
    borderRadius: Theme.radius.sm,
    padding: 12,
    marginTop: 14,
    borderWidth: 1,
    borderColor: 'rgba(239, 68, 68, 0.15)',
  },
  errorIcon: {
    marginRight: 8,
  },
  errorText: {
    color: Theme.colors.danger,
    fontSize: 13,
    fontWeight: '500',
    flex: 1,
    lineHeight: 18,
  },
  loginBtn: {
    backgroundColor: Theme.colors.accentStrong,
    paddingVertical: 14,
    borderRadius: Theme.radius.sm,
    alignItems: 'center',
    marginTop: 22,
    shadowColor: Theme.colors.accentStrong,
    shadowOffset: { width: 0, height: 4 },
    shadowOpacity: 0.2,
    shadowRadius: 6,
    elevation: 2,
  },
  loginBtnDisabled: { backgroundColor: '#A7F3D0' },
  loginBtnText: { color: '#FFFFFF', fontWeight: 'bold', fontSize: 16 },
  footerNote: {
    color: Theme.colors.textMuted,
    fontSize: 12,
    textAlign: 'center',
    marginTop: 24,
    fontWeight: '500',
  },
});

