// Starts the "Daily PageSpeed reports" GitHub workflow at the cron times in
// wrangler.jsonc. GITHUB_DISPATCH_TOKEN is a fine-grained GitHub token for
// this repository only, with "Actions: Read and write". It is never logged.
const DISPATCH_URL =
  'https://api.github.com/repos/suryanarayanand/PageSpeedTool/actions/workflows/daily-pages.yml/dispatches';

export async function dispatchDailyRun(env, fetchImpl = fetch) {
  if (!env.GITHUB_DISPATCH_TOKEN) {
    throw new Error('GITHUB_DISPATCH_TOKEN is not set; the daily run was not started.');
  }
  const response = await fetchImpl(DISPATCH_URL, {
    method: 'POST',
    headers: {
      Authorization: 'Bearer ' + env.GITHUB_DISPATCH_TOKEN,
      Accept: 'application/vnd.github+json',
      'X-GitHub-Api-Version': '2022-11-28',
      'User-Agent': 'pagespeed-scheduler',
      'Content-Type': 'application/json',
    },
    // No inputs: the workflow's defaults apply (all four publications,
    // both devices, GitHub cloud, PageSpeed website collector).
    body: JSON.stringify({ ref: 'main' }),
  });
  if (response.status !== 204) {
    throw new Error('GitHub did not start the daily run (HTTP ' + response.status + ').');
  }
  return response.status;
}

export default {
  async scheduled(controller, env, ctx) {
    ctx.waitUntil(dispatchDailyRun(env).then(
      () => console.log('Daily PageSpeed run started for ' + controller.cron),
    ));
  },
  async fetch() {
    return new Response('Not found', { status: 404 });
  },
};
