// vite-plugin-pwa generates sw.js. This module owns its registration and updates.
declare const __BUILD_HAS_SERVICE_WORKER__: boolean;

export async function startOffline(onUpdate: (apply: () => void) => void) {
  if (!__BUILD_HAS_SERVICE_WORKER__ || !('serviceWorker' in navigator)) return;

  try {
    const serviceWorker = navigator.serviceWorker;
    const registration = await serviceWorker.register(new URL('./sw.js', document.baseURI));
    const offerUpdate = () => {
      const waiting = registration.waiting;
      const controller = serviceWorker.controller;
      if (!waiting || !controller || waiting === controller || waiting.state !== 'installed') return;

      onUpdate(() => {
        serviceWorker.addEventListener('controllerchange', () => location.reload(), { once: true });
        waiting.postMessage({ type: 'SKIP_WAITING' });
      });
    };
    const observeInstall = () => {
      registration.installing?.addEventListener('statechange', offerUpdate);
    };
    registration.addEventListener('updatefound', observeInstall);
    observeInstall();
    offerUpdate();

    // Keep first-visit precache requests inside startup. An install that
    // became redundant must still let an online session use the engine.
    const installing = registration.installing ?? registration.active;
    if (!installing) return;
    await new Promise<void>((resolve) => {
      const finish = () => {
        if (installing.state !== 'activated' && installing.state !== 'redundant') return;
        installing.removeEventListener('statechange', finish);
        resolve();
      };
      installing.addEventListener('statechange', finish);
      finish();
    });
  } catch (error) {
    console.warn('Offline setup failed.', error);
  }
}
