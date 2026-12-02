// vite-plugin-pwa generates sw.js. This module owns its registration and updates.
declare const __BUILD_HAS_SERVICE_WORKER__: boolean;

export async function startOffline(onUpdate: (apply: () => void) => void) {
  if (!__BUILD_HAS_SERVICE_WORKER__ || !('serviceWorker' in navigator)) return;

  const serviceWorker = navigator.serviceWorker;
  const controlled = Boolean(serviceWorker.controller);
  const setup = configureOffline(serviceWorker, controlled, onUpdate).catch((error) => {
    console.warn('Offline setup failed.', error);
  });
  // A reload already served by a worker can verify while the browser
  // resolves registration and update jobs. First visits wait for precache.
  if (!controlled) await setup;
}

async function configureOffline(serviceWorker: ServiceWorkerContainer, controlled: boolean, onUpdate: (apply: () => void) => void) {
  const registration = controlled
    ? await serviceWorker.getRegistration()
    : await serviceWorker.register(new URL('./sw.js', document.baseURI));
  if (!registration) return;
  const offerUpdate = (waiting = registration.waiting) => {
    const controller = serviceWorker.controller;
    if (!waiting || !controller || waiting === controller || waiting.state !== 'installed') return;

    onUpdate(() => {
      serviceWorker.addEventListener('controllerchange', () => location.reload(), { once: true });
      waiting.postMessage({ type: 'SKIP_WAITING' });
    });
  };
  const observeInstall = () => {
    const installing = registration.installing;
    installing?.addEventListener('statechange', () => offerUpdate(installing));
  };
  registration.addEventListener('updatefound', observeInstall);
  observeInstall();
  offerUpdate();

  if (controlled || registration.active?.state === 'activated') return;
  const first = registration.installing ?? registration.waiting ?? registration.active;
  if (!first) return;
  await new Promise<void>((resolve) => {
    const finish = () => {
      if (!serviceWorker.controller && first.state !== 'activated' && first.state !== 'redundant') return;
      first.removeEventListener('statechange', finish);
      serviceWorker.removeEventListener('controllerchange', finish);
      resolve();
    };
    first.addEventListener('statechange', finish);
    serviceWorker.addEventListener('controllerchange', finish);
    finish();
  });
}
