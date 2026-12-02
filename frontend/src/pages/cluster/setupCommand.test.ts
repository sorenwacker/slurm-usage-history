import { describe, expect, it } from 'vitest';
import { agentSetupCommand } from './setupCommand';

describe('agentSetupCommand', () => {
  const command = agentSetupCommand("uv tool install 'pkg'", 'https://dash.example.org', 'deploy_abc');

  it('passes the deploy key in the environment, not as an argument', () => {
    expect(command).toContain('SLURM_DASHBOARD_DEPLOY_KEY=deploy_abc slurm-dashboard setup');
    expect(command).not.toContain('--deploy-key');
  });

  it('runs setup against the dashboard origin after installing', () => {
    expect(command).toBe(
      "uv tool install 'pkg' && SLURM_DASHBOARD_DEPLOY_KEY=deploy_abc slurm-dashboard setup --api-url https://dash.example.org",
    );
  });
});
