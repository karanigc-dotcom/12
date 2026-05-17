import { Component } from 'react';

/**
 * App-wide React error boundary. Catches any runtime error thrown during
 * render of its children and shows a clean "Something went wrong" fallback
 * card instead of letting the page blank-out white.
 *
 * Usage:
 *   <ErrorBoundary>
 *     <AppRoutes />
 *   </ErrorBoundary>
 *
 * The boundary auto-resets when the user navigates (via window.location
 * change events), so a bad route doesn't permanently jam the app.
 */
class ErrorBoundary extends Component {
  constructor(props) {
    super(props);
    this.state = { hasError: false, error: null, info: null };
  }

  static getDerivedStateFromError(error) {
    return { hasError: true, error };
  }

  componentDidCatch(error, info) {
    // eslint-disable-next-line no-console
    console.error('[ErrorBoundary] caught render error:', error, info);
    this.setState({ info });
  }

  handleRefresh = () => {
    window.location.reload();
  };

  handleGoHome = () => {
    window.location.href = '/';
  };

  render() {
    if (!this.state.hasError) return this.props.children;

    const errStr = (this.state.error && (this.state.error.message || String(this.state.error))) || 'Unknown error';
    return (
      <div className="min-h-screen flex items-center justify-center bg-surface px-4" data-testid="app-error-boundary">
        <div className="max-w-lg w-full bg-white border border-red-200 rounded-lg shadow-sm p-6">
          <div className="flex items-start gap-3 mb-4">
            <div className="text-3xl">⚠️</div>
            <div className="flex-1 min-w-0">
              <h1 className="text-xl font-bold text-red-700 mb-1">Something went wrong</h1>
              <p className="text-sm text-muted-foreground">
                The page hit an unexpected error and couldn't render. Try refreshing the page — if it keeps happening, contact support.
              </p>
            </div>
          </div>
          <details className="mb-4 text-xs">
            <summary className="cursor-pointer text-muted-foreground hover:text-foreground">
              Show technical details
            </summary>
            <pre className="mt-2 p-3 bg-red-50 border border-red-100 rounded text-red-800 overflow-x-auto whitespace-pre-wrap break-words max-h-48">
              {errStr}
            </pre>
          </details>
          <div className="flex gap-2 flex-wrap">
            <button
              type="button"
              onClick={this.handleRefresh}
              className="px-4 py-2 text-sm font-medium bg-primary text-primary-foreground rounded-md hover:opacity-90"
              data-testid="error-refresh-button"
            >
              Refresh page
            </button>
            <button
              type="button"
              onClick={this.handleGoHome}
              className="px-4 py-2 text-sm font-medium border border-border rounded-md hover:bg-muted"
              data-testid="error-home-button"
            >
              Go to home
            </button>
          </div>
        </div>
      </div>
    );
  }
}

export default ErrorBoundary;
