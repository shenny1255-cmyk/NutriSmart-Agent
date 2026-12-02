import React from 'react';
import { StyleSheet, Platform } from 'react-native';
import { createBottomTabNavigator } from '@react-navigation/bottom-tabs';
import { Footprints, Camera, Calendar, User, BookOpen, NotebookPen, MessageCircle, Home } from 'lucide-react-native';

import HomeScreen from '../screens/HomeScreen';
import FoodScanScreen from '../screens/FoodScanScreen';
import PlanScreen from '../screens/PlanScreen';
import ProfileScreen from '../screens/ProfileScreen';
import ArticlesScreen from '../screens/ArticlesScreen';
import JournalScreen from '../screens/JournalScreen';
import ChatScreen from '../screens/ChatScreen';
import { usePreferences } from '../context/PreferencesContext';

const Tab = createBottomTabNavigator();

export default function MainTabNavigator() {
  const {Theme,dark,t}=usePreferences();
  const styles=makeStyles(Theme);
  return (
    <Tab.Navigator
      screenOptions={({ route }) => ({
        headerShown: false,
        tabBarShowLabel: true,
        tabBarActiveTintColor: Theme.colors.accentStrong,
        tabBarInactiveTintColor: Theme.colors.textMuted,
        tabBarStyle: styles.tabBar,
        tabBarLabelStyle: styles.tabBarLabel,
        tabBarIcon: ({ focused, color, size }) => {
          const iconSize = focused ? 24 : 22;

          if (route.name === 'TabHome') {
            return <Home size={iconSize} color={color} />;
          } else if (route.name === 'TabFoodScan') {
            return <Camera size={iconSize} color={color} />;
          } else if (route.name === 'TabPlan') {
            return <Calendar size={iconSize} color={color} />;
          } else if (route.name === 'TabJournal') { return <NotebookPen size={iconSize} color={color}/>;
          } else if (route.name === 'TabExplore') { return <BookOpen size={iconSize} color={color}/>;
          } else if (route.name === 'TabChat') { return <MessageCircle size={iconSize} color={color}/>;
          } else if (route.name === 'TabProfile') {
            return <User size={iconSize} color={color} />;
          }
        },
      })}
    >
      <Tab.Screen
        name="TabHome"
        component={HomeScreen}
        options={{ tabBarLabel: t('Trang chủ') }}
      />
      <Tab.Screen
        name="TabFoodScan"
        component={FoodScanScreen}
        options={{ tabBarLabel: t('Phân tích món ăn'), tabBarButton:()=>null, tabBarItemStyle:{display:'none'} }}
      />
      <Tab.Screen
        name="TabPlan"
        component={PlanScreen}
        options={{ tabBarLabel: t('Lộ trình'), tabBarButton:()=>null, tabBarItemStyle:{display:'none'} }}
      />
      <Tab.Screen name="TabJournal" component={JournalScreen} options={{tabBarLabel:t('Nhật ký')}} />
      <Tab.Screen name="TabExplore" component={ArticlesScreen} options={{tabBarLabel:t('Khám phá')}} />
      <Tab.Screen name="TabChat" component={ChatScreen} options={{tabBarLabel:t('Trợ lý AI')}} />
      <Tab.Screen
        name="TabProfile"
        component={ProfileScreen}
        options={{ tabBarLabel: t('Cá nhân') }}
      />
    </Tab.Navigator>
  );
}

const makeStyles = Theme => StyleSheet.create({
  tabBar: {
    backgroundColor: Theme.colors.card,
    borderTopWidth: 1,
    borderTopColor: Theme.colors.border,
    height: Platform.OS === 'ios' ? 88 : 64,
    paddingBottom: Platform.OS === 'ios' ? 28 : 10,
    paddingTop: 8,
    elevation: 8,
    shadowColor: '#000',
    shadowOffset: { width: 0, height: -2 },
    shadowOpacity: 0.05,
    shadowRadius: 6,
  },
  tabBarLabel: {
    fontSize: 11,
    fontWeight: '700',
    marginTop: 2,
  },
});
