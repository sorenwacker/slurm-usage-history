import { useState, useEffect, useCallback } from 'react';
import { useNavigate } from 'react-router-dom';
import { adminClient } from '../api/adminClient';
import { AdminLayout } from '../components/AdminLayout';

import { API_BASE_URL } from '../api/baseUrl';
import { type AdminLists, repeatsDeployment } from '../utils/adminLists';

interface EmailListProps {
  title: string;
  description: string;
  emails: string[];
  onChange: (emails: string[]) => void;
  fromDeployment: string[];
  deployment: AdminLists | undefined;
}

function EmailList({ title, description, emails, onChange, fromDeployment, deployment }: EmailListProps) {
  const [draft, setDraft] = useState('');

  const add = () => {
    const email = draft.trim();
    if (email && !emails.includes(email)) {
      onChange([...emails, email]);
      setDraft('');
    }
  };

  return (
    <section className="cp-card">
      <h3>{title}</h3>
      <p className="cp-muted">{description}</p>
      <div className="cp-inline-form">
        <input
          type="email"
          placeholder="email@example.com"
          value={draft}
          onChange={(e) => setDraft(e.target.value)}
          onKeyDown={(e) => {
            if (e.key === 'Enter') {
              e.preventDefault();
              add();
            }
          }}
        />
        <button type="button" className="cp-btn" onClick={add}>
          Add
        </button>
      </div>
      {fromDeployment.length + emails.length > 0 ? (
        <div className="cp-chips">
          {fromDeployment.map((email) => (
            <span key={`deployment-${email}`} className="cp-chip" title="Set in the deployment's environment; remove it there">
              {email} <span className="cp-muted">from deployment</span>
            </span>
          ))}
          {emails.map((email) => {
            const note = repeatsDeployment(email, deployment);
            return (
              <span key={email} className="cp-chip" title={note ?? undefined}>
                {email}
                {note && <span className="cp-muted"> {note}</span>}
                <button type="button" title="Remove" onClick={() => onChange(emails.filter((e) => e !== email))}>
                  ×
                </button>
              </span>
            );
          })}
        </div>
      ) : (
        <p className="cp-muted">None configured</p>
      )}
    </section>
  );
}

export function AdminUsers() {
  const [adminEmails, setAdminEmails] = useState<string[]>([]);
  const [superadminEmails, setSuperadminEmails] = useState<string[]>([]);
  const [deployment, setDeployment] = useState<AdminLists | undefined>(undefined);
  const [loading, setLoading] = useState(true);
  const [saving, setSaving] = useState(false);
  const [error, setError] = useState('');
  const [success, setSuccess] = useState('');
  const navigate = useNavigate();

  const loadEmails = useCallback(async () => {
    try {
      const response = await fetch(`${API_BASE_URL}/api/admin/admin-emails`, {
        headers: adminClient.authHeaders(),
        credentials: 'include',
      });
      if (!response.ok) throw new Error('Failed to load admin emails');
      const data = await response.json();
      setAdminEmails(data.admin_emails || []);
      setSuperadminEmails(data.superadmin_emails || []);
      setDeployment(data.deployment);
      setError('');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to load admin emails');
    } finally {
      setLoading(false);
    }
  }, []);

  useEffect(() => {
    adminClient.hasSession().then((ok) => {
      if (!ok) {
        navigate('/admin/login');
        return;
      }
      loadEmails();
    });
  }, [navigate, loadEmails]);

  const handleSave = async () => {
    setSaving(true);
    setError('');
    setSuccess('');

    try {
      const response = await fetch(`${API_BASE_URL}/api/admin/admin-emails`, {
        method: 'POST',
        headers: { ...adminClient.authHeaders(), 'Content-Type': 'application/json' },
        credentials: 'include',
        body: JSON.stringify({
          admin_emails: adminEmails,
          superadmin_emails: superadminEmails,
        }),
      });

      if (!response.ok) {
        const errorData = await response.json();
        throw new Error(errorData.detail || 'Failed to update admin emails');
      }

      setSuccess('Admin emails updated; they apply from the next request.');
    } catch (err) {
      setError(err instanceof Error ? err.message : 'Failed to update admin emails');
    } finally {
      setSaving(false);
    }
  };

  return (
    <AdminLayout title="Admin Users" subtitle="Manage admin and superadmin access by SAML email address">
      {error && (
        <div className="cp-message cp-message-error">
          <span>{error}</span>
          <button type="button" onClick={() => setError('')}>Dismiss</button>
        </div>
      )}
      {success && (
        <div className="cp-message cp-message-ok">
          <span>{success}</span>
          <button type="button" onClick={() => setSuccess('')}>Dismiss</button>
        </div>
      )}

      <section className="cp-card cp-card-info">
        <h3>About admin access</h3>
        <ul>
          <li><strong>Admin</strong>: sees per-user data on the dashboard (Users filter, colour by User); no access to this admin panel</li>
          <li><strong>Superadmin</strong>: per-user data and this admin panel: clusters, agent keys, labels, configuration and these lists</li>
          <li>Users authenticate through SAML and receive their role by their email address</li>
          <li>A role comes from the deployment's environment lists and the lists below together; entries marked "from deployment" are removed in the deployment, not here</li>
          <li>Changes take effect on the next request, without a restart; a superadmin moved to Admin loses this panel at once</li>
        </ul>
      </section>

      {loading ? (
        <p className="cp-muted">Loading</p>
      ) : (
        <>
          <EmailList
            title="Superadmin emails"
            description="Users with these email addresses have full administrative access"
            emails={superadminEmails}
            onChange={setSuperadminEmails}
            fromDeployment={deployment?.superadmin_emails ?? []}
            deployment={deployment}
          />
          <EmailList
            title="Admin emails"
            description="Users with these email addresses have standard administrative access"
            emails={adminEmails}
            onChange={setAdminEmails}
            fromDeployment={deployment?.admin_emails ?? []}
            deployment={deployment}
          />
          <div className="cp-actions">
            <button type="button" className="cp-btn cp-btn-primary" onClick={handleSave} disabled={saving}>
              {saving ? 'Saving...' : 'Save changes'}
            </button>
            <button type="button" className="cp-btn" onClick={loadEmails} disabled={saving}>
              Reset
            </button>
          </div>
        </>
      )}
    </AdminLayout>
  );
}
