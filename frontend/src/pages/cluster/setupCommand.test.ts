import { describe, expect, it } from 'vitest';
import { agentInstallCommands, agentSetupCommand } from './setupCommand';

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

describe('agentInstallCommands', () => {
  it('pins a release to its tag', () => {
    const [uv, pip] = agentInstallCommands('0.8.13');
    expect(uv.install).toBe(
      "uv tool install --python 3.12 'slurm-usage-history[agent] @ git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git@v0.8.13'",
    );
    expect(pip.install).toBe(
      "pip install 'git+https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git@v0.8.13#egg=slurm-usage-history[agent]'",
    );
  });

  it('pins a development build to its commit', () => {
    expect(agentInstallCommands('0.8.14.dev3+gabc1234.d20261208')[0].install).toContain('.git@abc1234');
  });

  it('leaves the tag to fill in when the version is unknown', () => {
    expect(agentInstallCommands('unknown')[0].install).toContain('.git@vX.Y.Z');
    expect(agentInstallCommands(undefined)[0].install).toContain('.git@vX.Y.Z');
  });
});
