/**
 * The shell command an admin copies to install the agent and run its setup.
 *
 * The deploy key goes in the environment of the setup process, not on its command
 * line: other users of a shared login node can read command-line arguments.
 */
export function agentSetupCommand(install: string, origin: string, deployKey: string): string {
  return `${install} && SLURM_DASHBOARD_DEPLOY_KEY=${deployKey} slurm-dashboard setup --api-url ${origin}`;
}

const AGENT_PACKAGE = 'slurm-usage-history[agent]';
const AGENT_REPO = 'https://gitlab.ewi.tudelft.nl/reit/slurm-usage-history.git';

/**
 * The git ref to install: the release tag of a release, the commit of a development build
 * (setuptools-scm versions such as 0.8.14.dev3+gabc1234), else the placeholder vX.Y.Z to fill in.
 * A ref fixes the code that runs on the login node; the main branch would change with every push.
 */
function releaseRef(version: string | undefined): string {
  if (version && /^\d+\.\d+\.\d+$/.test(version)) return `v${version}`;
  const commit = version?.match(/\+g([0-9a-f]{7,40})/);
  return commit ? commit[1] : 'vX.Y.Z';
}

/** The uv and pip commands that install the agent at the dashboard's own version. */
export function agentInstallCommands(version: string | undefined): { label: string; install: string }[] {
  const source = `${AGENT_REPO}@${releaseRef(version)}`;
  return [
    { label: 'uv', install: `uv tool install --python 3.12 '${AGENT_PACKAGE} @ git+${source}'` },
    { label: 'pip', install: `pip install 'git+${source}#egg=${AGENT_PACKAGE}'` },
  ];
}
