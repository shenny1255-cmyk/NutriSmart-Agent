import React from 'react';
import { Image } from 'react-native';

export function LogoMark({ size = 40 }) {
  return <Image source={require('../assets/healthyroute-logo.png')}
    style={{ width: size, height: size, borderRadius: size * 0.22 }}
    resizeMode="contain" accessible={false} />;
}
