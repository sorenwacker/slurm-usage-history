/**
 * API client for admin endpoints
 */

import { API_BASE_URL } from './baseUrl';

export interface ClusterCreate {
  name: string;
  description?: string;
  contact_email?: string;
  location?: string;
}

export interface ClusterUpdate {
  description?: string;
  contact_email?: string;
  location?: string;
  active?: boolean;
}

export interface Cluster {
  id: string;
  name: string;
  description?: string;
  contact_email?: string;
  location?: string;
  api_key?: string;        // full key, present only in the response that issued it
  api_key_prefix: string;
  api_key_created: string;
  active: boolean;
  archived?: boolean;
  last_config_sync?: string | null;  // only in the cluster list
  created_at: string;
  updated_at: string;
  last_submission?: string;
  total_jobs_submitted: number;

  // Deploy key fields
  deploy_key_created?: string;
  deploy_key_expires_at?: string;
  deploy_key_used?: boolean;
  deploy_key_used_at?: string;
  deploy_key_used_from_ip?: string;
}

export interface ClusterListResponse {
  clusters: Cluster[];
  total: number;
  default_cluster_id?: string | null;
}

export interface APIKeyRotateResponse {
  cluster_id: string;
  new_api_key: string;
  message: string;
}

export interface DeployKeyResponse {
  status: string;
  deploy_key: string;
  message: string;
}

class AdminClient {
  /** Headers for admin API calls made outside this client; the admin_session cookie authenticates them. */
  authHeaders(): HeadersInit {
    return this.getAuthHeaders();
  }

  private getAuthHeaders(): HeadersInit {
    return { 'Content-Type': 'application/json' };
  }

  /** Whether the browser holds a valid admin session; the HttpOnly cookie itself cannot be read by the page. */
  async hasSession(): Promise<boolean> {
    const response = await fetch(`${API_BASE_URL}/api/admin/session`, { credentials: 'include' });
    return response.ok;
  }

  async getClusters(): Promise<ClusterListResponse> {
    const response = await fetch(`${API_BASE_URL}/api/admin/clusters`, {
      headers: this.getAuthHeaders(),
      credentials: 'include',
    });

    if (!response.ok) {
      throw new Error('Failed to fetch clusters');
    }

    return response.json();
  }

  async getCluster(id: string): Promise<Cluster> {
    const response = await fetch(`${API_BASE_URL}/api/admin/clusters/${id}`, {
      headers: this.getAuthHeaders(),
      credentials: 'include',
    });

    if (!response.ok) {
      throw new Error('Failed to fetch cluster');
    }

    return response.json();
  }

  async createCluster(data: ClusterCreate): Promise<Cluster> {
    const response = await fetch(`${API_BASE_URL}/api/admin/clusters`, {
      method: 'POST',
      headers: this.getAuthHeaders(),
      credentials: 'include',
      body: JSON.stringify(data),
    });

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || 'Failed to create cluster');
    }

    return response.json();
  }

  async updateCluster(id: string, data: ClusterUpdate): Promise<Cluster> {
    const response = await fetch(`${API_BASE_URL}/api/admin/clusters/${id}`, {
      method: 'PATCH',
      headers: this.getAuthHeaders(),
      credentials: 'include',
      body: JSON.stringify(data),
    });

    if (!response.ok) {
      throw new Error('Failed to update cluster');
    }

    return response.json();
  }

  /** Archive (delete every key, keep the history visible) or restore a cluster. */
  async setArchived(id: string, archived: boolean): Promise<Cluster> {
    const response = await fetch(`${API_BASE_URL}/api/admin/clusters/${id}/${archived ? 'archive' : 'restore'}`, {
      method: 'POST',
      headers: this.getAuthHeaders(),
      credentials: 'include',
    });

    if (!response.ok) {
      const error = await response.json().catch(() => ({}));
      throw new Error(error.detail || `Failed to ${archived ? 'archive' : 'restore'} cluster`);
    }

    return response.json();
  }

  /** Make a cluster the one the dashboard opens on, or clear the default with null. */
  async setDefaultCluster(clusterId: string | null): Promise<void> {
    const response = await fetch(`${API_BASE_URL}/api/admin/default-cluster`, {
      method: 'PUT',
      headers: this.getAuthHeaders(),
      credentials: 'include',
      body: JSON.stringify({ cluster_id: clusterId }),
    });

    if (!response.ok) {
      throw new Error('Failed to set the default cluster');
    }
  }

  async deleteCluster(id: string): Promise<void> {
    const response = await fetch(`${API_BASE_URL}/api/admin/clusters/${id}`, {
      method: 'DELETE',
      headers: this.getAuthHeaders(),
      credentials: 'include',
    });

    if (!response.ok) {
      throw new Error('Failed to delete cluster');
    }
  }

  async rotateAPIKey(clusterId: string): Promise<APIKeyRotateResponse> {
    const response = await fetch(`${API_BASE_URL}/api/admin/clusters/rotate-key`, {
      method: 'POST',
      headers: this.getAuthHeaders(),
      credentials: 'include',
      body: JSON.stringify({ cluster_id: clusterId }),
    });

    if (!response.ok) {
      throw new Error('Failed to rotate API key');
    }

    return response.json();
  }

  async generateDeployKey(clusterId: string): Promise<DeployKeyResponse> {
    const response = await fetch(`${API_BASE_URL}/api/admin/clusters/${clusterId}/deploy-key`, {
      method: 'POST',
      headers: this.getAuthHeaders(),
      credentials: 'include',
    });

    if (!response.ok) {
      throw new Error('Failed to generate deploy key');
    }

    return response.json();
  }

  async reloadData(): Promise<{ success: boolean; message: string; date_ranges: Record<string, { min_date: string; max_date: string }> }> {
    const response = await fetch(`${API_BASE_URL}/api/data/reload`, {
      method: 'POST',
      headers: this.getAuthHeaders(),
      credentials: 'include',
    });

    if (!response.ok) {
      const error = await response.json();
      throw new Error(error.detail || 'Failed to reload data');
    }

    return response.json();
  }
}

export const adminClient = new AdminClient();
