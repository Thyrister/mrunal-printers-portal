import React from 'react';
import ReactDOM from 'react-dom/client';
import { BrowserRouter } from 'react-router-dom';
import { QueryClient, QueryClientProvider } from '@tanstack/react-query';
import { ConfigProvider, App as AntApp, theme } from 'antd';
import { AuthProvider } from './context/AuthContext';
import { ThemeProvider, useTheme } from './context/ThemeContext';
import App from './App';
import './index.css';

const queryClient = new QueryClient({
  defaultOptions: {
    queries: { retry: 1, refetchOnWindowFocus: false, staleTime: 30_000 },
  },
});

function ThemedApp() {
  const { isDark } = useTheme();

  return (
    <ConfigProvider
      // On submit, jump to the first required field that was left empty.
      form={{ scrollToFirstError: { behavior: 'smooth', block: 'center' } }}
      theme={{
        algorithm: isDark ? theme.darkAlgorithm : theme.defaultAlgorithm,
        token: {
          colorPrimary: '#8B6F47',
          colorTextBase: isDark ? '#e8e8e8' : '#1a1005',
          colorText: isDark ? '#e8e8e8' : '#1a1005',
          colorTextSecondary: isDark ? '#aaa' : '#5C4A3A',
          colorTextPlaceholder: isDark ? '#666' : '#B8A690',
          colorBgBase: isDark ? '#1a1a1a' : '#FDF6EE',
          colorBgContainer: isDark ? '#242424' : '#FFFBF5',
          colorBgElevated: isDark ? '#2a2a2a' : '#FFFFFF',
          colorBgLayout: isDark ? '#111111' : '#F5EDE0',
          colorBorder: isDark ? '#3a3a3a' : '#E8DDD0',
          colorBorderSecondary: isDark ? '#333' : '#F0E6D8',
          borderRadius: 10,
          fontFamily: "'Poppins', -apple-system, BlinkMacSystemFont, 'Segoe UI', Roboto, sans-serif",
        },
        components: {
          Layout: {
            siderBg: isDark ? '#1a1a1a' : '#FFFBF5',
            headerBg: isDark ? '#1a1a1a' : '#FFFBF5',
          },
          Menu: {
            itemBg: 'transparent',
            subMenuItemBg: 'transparent',
            itemSelectedBg: isDark ? '#333' : '#F0E6D8',
            itemSelectedColor: isDark ? '#D4A76A' : '#6B4E2E',
            itemHoverBg: isDark ? '#2a2a2a' : '#F5EDE0',
          },
          Button: {
            primaryColor: '#FFFFFF',
            algorithm: true,
          },
          Card: {
            colorBgContainer: isDark ? '#242424' : '#FFFBF5',
          },
          Table: {
            colorBgContainer: isDark ? '#242424' : '#FFFBF5',
            headerBg: isDark ? '#2a2a2a' : '#F5EDE0',
          },
          Input: {
            colorBgContainer: isDark ? '#2a2a2a' : '#FFFFFF',
            colorText: isDark ? '#e8e8e8' : '#1a1005',
            colorTextPlaceholder: isDark ? '#666' : '#B8A690',
          },
        },
      }}
    >
      <AntApp>
        <AuthProvider>
          <App />
        </AuthProvider>
      </AntApp>
    </ConfigProvider>
  );
}

ReactDOM.createRoot(document.getElementById('root')!).render(
  <React.StrictMode>
    <BrowserRouter>
      <QueryClientProvider client={queryClient}>
        <ThemeProvider>
          <ThemedApp />
        </ThemeProvider>
      </QueryClientProvider>
    </BrowserRouter>
  </React.StrictMode>
);
