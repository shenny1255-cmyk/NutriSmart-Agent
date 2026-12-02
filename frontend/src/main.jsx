import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import App from './App.jsx';
import ErrorBoundary from './components/ErrorBoundary.jsx';
import './index.css';
import { PreferencesProvider } from './lib/preferences.jsx';

ReactDOM.createRoot(document.getElementById('root')).render(
  <React.StrictMode>
    <ErrorBoundary>
      <BrowserRouter>
        <PreferencesProvider><App /></PreferencesProvider>
      </BrowserRouter>
    </ErrorBoundary>
  </React.StrictMode>
);