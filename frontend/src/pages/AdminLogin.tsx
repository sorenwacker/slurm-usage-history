import { useState, useEffect } from 'react';
import { useNavigate } from 'react-router-dom';
import { adminClient } from '../api/adminClient';
import { authApi } from '../api/client';
import { adminLoginState, adminSamlLoginUrl, type AdminLoginState } from '../utils/adminLogin';
import './admin.css';

const API_BASE_URL = import.meta.env.VITE_API_URL || 'http://localhost:8100';

export function AdminLogin() {
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [error, setError] = useState('');
  const [loading, setLoading] = useState(false);
  const [loginState, setLoginState] = useState<AdminLoginState | null>(null);
  const navigate = useNavigate();

  // Decide from the SAML session without redirecting, so the password form stays reachable
  useEffect(() => {
    const checkSamlAuth = async () => {
      try {
        const samlEnabled = await authApi.isSamlEnabled();
        const state = adminLoginState(samlEnabled, samlEnabled ? await authApi.getSignedInUser() : null);
        if (state.kind !== 'open-panel') {
          setLoginState(state);
          return;
        }
        const response = await fetch(`${API_BASE_URL}/api/admin/saml-token`, { credentials: 'include' });
        const data = await response.json().catch(() => ({}));
        if (!response.ok) {
          setLoginState({ kind: 'refused', notice: data.detail || `The admin panel token was refused (${response.status})` });
          return;
        }
        localStorage.setItem('admin_token', data.access_token);
        localStorage.setItem('admin_token_expires', (Date.now() + data.expires_in * 1000).toString());
        navigate('/admin/clusters');
      } catch (err) {
        setError(err instanceof Error ? err.message : 'Could not check the SAML session');
        setLoginState({ kind: 'password-only' });
      }
    };

    checkSamlAuth();
  }, [navigate]);

  const handleSubmit = async (e: React.FormEvent) => {
    e.preventDefault();
    setError('');
    setLoading(true);

    try {
      await adminClient.login(username, password);
      navigate('/admin/clusters');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Login failed');
    } finally {
      setLoading(false);
    }
  };

  // Show loading while checking SAML authentication
  if (loginState === null) {
    return (
      <div className="login-container">
        <div className="login-wrapper">
          <div className="login-card">
            <div className="login-header">
              <h2 className="login-title">Checking authentication...</h2>
            </div>
            <div className="loading-spinner"></div>
          </div>
        </div>
      </div>
    );
  }

  return (
    <div className="login-container">
      <div className="login-wrapper">
        {/* Login Card */}
        <div className="login-card">
          {/* Header */}
          <div className="login-header">
            <h2 className="login-title">Admin Login</h2>
            <p className="login-subtitle">
              SLURM Usage History - Cluster Management
            </p>
          </div>

          {/* Error Message */}
          {error && (
            <div className="cp-message cp-message-error">
              <span>{error}</span>
              <button type="button" onClick={() => setError('')}>Dismiss</button>
            </div>
          )}

          {loginState.kind === 'refused' && (
            <div className="cp-message cp-message-info" role="status">
              <span>{loginState.notice}</span>
            </div>
          )}

          {loginState.kind === 'offer-saml' && (
            <>
              <a className="login-submit login-saml" href={adminSamlLoginUrl(API_BASE_URL, window.location.origin)}>
                Sign in with your institutional account
              </a>
              <p className="login-alternative">or with a password admin account</p>
            </>
          )}

          {/* Form */}
          <form className="login-form" onSubmit={handleSubmit}>
            {/* Username */}
            <div className="login-form-group">
              <label htmlFor="username" className="login-label">
                Username
              </label>
              <input
                id="username"
                name="username"
                type="text"
                required
                className="login-input"
                placeholder="Enter your username"
                value={username}
                onChange={(e) => setUsername(e.target.value)}
              />
            </div>

            {/* Password */}
            <div className="login-form-group">
              <label htmlFor="password" className="login-label">
                Password
              </label>
              <input
                id="password"
                name="password"
                type="password"
                required
                className="login-input"
                placeholder="Enter your password"
                value={password}
                onChange={(e) => setPassword(e.target.value)}
              />
            </div>

            {/* Submit Button */}
            <button
              type="submit"
              disabled={loading}
              className="login-submit"
            >
              {loading ? (
                <>
                  <div className="login-spinner"></div>
                  Logging in...
                </>
              ) : (
                'Sign in'
              )}
            </button>
          </form>
        </div>

        {/* Back Link */}
        <div className="login-back">
          <a href="/" className="login-back-link">
            <span className="login-back-arrow">←</span>
            Back to Dashboard
          </a>
        </div>
      </div>
    </div>
  );
}
