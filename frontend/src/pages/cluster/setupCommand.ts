/**
 * The shell command an admin copies to install the agent and run its setup.
 *
 * The deploy key goes in the environment of the setup process, not on its command
 * line: other users of a shared login node can read command-line arguments.
 */
export function agentSetupCommand(install: string, origin: string, deployKey: string): string {
  return `${install} && SLURM_DASHBOARD_DEPLOY_KEY=${deployKey} slurm-dashboard setup --api-url ${origin}`;
}
