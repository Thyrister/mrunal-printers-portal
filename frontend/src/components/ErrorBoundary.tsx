import React from 'react';
import { Result, Button } from 'antd';

interface Props {
  children: React.ReactNode;
}

interface State {
  hasError: boolean;
  error: Error | null;
}

export default class ErrorBoundary extends React.Component<Props, State> {
  constructor(props: Props) {
    super(props);
    this.state = { hasError: false, error: null };
  }

  static getDerivedStateFromError(error: Error): State {
    return { hasError: true, error };
  }

  componentDidCatch(error: Error, errorInfo: React.ErrorInfo) {
    console.error('ErrorBoundary caught:', error, errorInfo);
    // Auto-recover from stale-bundle / chunk-load errors after a deploy.
    // These show up as ChunkLoadError or "Failed to fetch dynamically imported module".
    const msg = `${error?.name || ''} ${error?.message || ''}`;
    const isChunkError =
      /ChunkLoadError|Loading chunk|Failed to fetch dynamically imported module|Importing a module script failed/i.test(msg);
    if (isChunkError) {
      const KEY = '__chunk_reload_attempt__';
      const attempts = Number(sessionStorage.getItem(KEY) || '0');
      if (attempts < 1) {
        sessionStorage.setItem(KEY, String(attempts + 1));
        // Force a fresh fetch of index.html and assets.
        window.location.reload();
        return;
      }
    } else {
      sessionStorage.removeItem('__chunk_reload_attempt__');
    }
  }

  render() {
    if (this.state.hasError) {
      const errMsg = this.state.error?.message || '';
      return (
        <div style={{ display: 'flex', justifyContent: 'center', alignItems: 'center', minHeight: '100vh' }}>
          <Result
            status="error"
            title="Something went wrong"
            subTitle={
              <div style={{ textAlign: 'center' }}>
                <div>An unexpected error occurred. Please try refreshing the page.</div>
                {errMsg && (
                  <div style={{ marginTop: 8, fontSize: 12, color: '#999', wordBreak: 'break-word', maxWidth: 480 }}>
                    {errMsg}
                  </div>
                )}
              </div>
            }
            extra={
              <Button type="primary" onClick={() => {
                sessionStorage.removeItem('__chunk_reload_attempt__');
                window.location.reload();
              }}>
                Refresh Page
              </Button>
            }
          />
        </div>
      );
    }
    return this.props.children;
  }
}
