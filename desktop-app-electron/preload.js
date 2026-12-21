/**
 * jprq — Preload script
 * ---------------------------------------------------
 * Renderer (index.html) contextIsolation yoqilgan bo'lgani uchun
 * Node.js'ga to'g'ridan-to'g'ri kira olmaydi — shu fayl orqali
 * faqat kerakli funksiyalarni xavfsiz "ochib" beramiz.
 */

const { contextBridge, ipcRenderer } = require("electron");

contextBridge.exposeInMainWorld("electronAPI", {
  requestSystemAccess: () => ipcRenderer.invoke("request-system-access"),
  getSystemAccessStatus: () => ipcRenderer.invoke("get-system-access-status"),

  startTunnel: (port, domain, protection, useRelay, relaySubdomain, ownDomain, relayDomain) =>
    ipcRenderer.invoke("start-tunnel", { port, domain, protection, useRelay, relaySubdomain, ownDomain, relayDomain }),
  stopTunnel: (tunnelId) => ipcRenderer.invoke("stop-tunnel", { tunnelId }),
  listTunnels: () => ipcRenderer.invoke("list-tunnels"),

  checkCloudflareLogin: () => ipcRenderer.invoke("check-cloudflare-login"),
  cloudflareLogin: () => ipcRenderer.invoke("cloudflare-login"),

  onTunnelClosed: (callback) => {
    ipcRenderer.on("tunnel-closed", (event, data) => callback(data));
  },
  onTunnelVerifying: (callback) => {
    ipcRenderer.on("tunnel-verifying", (event, data) => callback(data));
  },
  onTunnelRequest: (callback) => {
    ipcRenderer.on("tunnel-request", (event, data) => callback(data));
  },

  openExternal: (url) => ipcRenderer.invoke("open-external", url),
  getAppVersion: () => ipcRenderer.invoke("get-app-version"),
  getWarmupState: () => ipcRenderer.invoke("get-warmup-state"),
  onWarmupStatus: (callback) => {
    ipcRenderer.on("warmup-status", (event, data) => callback(data));
  },
  scanLocalPorts: () => ipcRenderer.invoke("scan-local-ports"),
  getOnboardingSeen: () => ipcRenderer.invoke("get-onboarding-seen"),
  markOnboardingSeen: () => ipcRenderer.invoke("mark-onboarding-seen"),

  installUpdateNow: () => ipcRenderer.invoke("install-update-now"),
  checkForUpdates: () => ipcRenderer.invoke("check-for-updates"),
  testConnection: () => ipcRenderer.invoke("test-connection"),
  runDiagnostics: (payload) => ipcRenderer.invoke("run-diagnostics", payload || {}),
  onUpdateStatus: (callback) => {
    ipcRenderer.on("update-status", (event, data) => callback(data));
  },

  logRendererError: (message, stack) => ipcRenderer.invoke("log-renderer-error", { message, stack }),
  openLogFolder: () => ipcRenderer.invoke("open-log-folder"),
  getLogFileSize: () => ipcRenderer.invoke("get-log-file-size"),

  getRecentTunnels: () => ipcRenderer.invoke("get-recent-tunnels"),
  clearRecentTunnels: () => ipcRenderer.invoke("clear-recent-tunnels"),
  onOpenNewTunnelShortcut: (callback) => {
    ipcRenderer.on("open-new-tunnel-shortcut", () => callback());
  },

  // Litsenziya
  getLicenseStatus: () => ipcRenderer.invoke("get-license-status"),
  activateLicense: (key) => ipcRenderer.invoke("activate-license", { key }),
  deactivateLicense: () => ipcRenderer.invoke("deactivate-license"),

  googleLogin: () => ipcRenderer.invoke("google-login"),
  getAuthProviders: () => ipcRenderer.invoke("auth-providers"),
  githubLogin: () => ipcRenderer.invoke("github-login"),
  cancelGithubLogin: () => ipcRenderer.invoke("github-login-cancel"),
  onGithubCode: (callback) => {
    ipcRenderer.on("github-code", (event, data) => callback(data));
  },
  getAccount: () => ipcRenderer.invoke("get-account"),
  syncLicense: () => ipcRenderer.invoke("sync-license"),
  getPrefs: () => ipcRenderer.invoke("get-prefs"),
  setPref: (key, value) => ipcRenderer.invoke("set-pref", { key, value }),
  copyCliToken: () => ipcRenderer.invoke("copy-cli-token"),
  signOut: () => ipcRenderer.invoke("sign-out"),

  getReferralEmail: () => ipcRenderer.invoke("get-referral-email"),
  getReferralStatus: (email) => ipcRenderer.invoke("get-referral-status", { email }),

  // Mening ALTB manzillarim
  getAltbAddresses: () => ipcRenderer.invoke("get-altb-addresses"),
  deleteAltbAddress: (name) => ipcRenderer.invoke("delete-altb-address", { name }),
  getDefaultAltbName: () => ipcRenderer.invoke("get-default-altb-name"),
  setDefaultAltbName: (name) => ipcRenderer.invoke("set-default-altb-name", { name }),

  // Pro xususiyatlar
  exportRequests: () => ipcRenderer.invoke("export-requests"),
  getRequestDetail: (requestId) => ipcRenderer.invoke("get-request-detail", { requestId }),
  replayRequest: (requestId) => ipcRenderer.invoke("replay-request", { requestId }),

  // ALTB Relay (*.altb.dev)
  getRelayConfig: () => ipcRenderer.invoke("get-relay-config"),
  setRelayConfig: (relayUrl, relayDomain) => ipcRenderer.invoke("set-relay-config", { relayUrl, relayDomain }),
  onRelaySuspended: (callback) => {
    ipcRenderer.on("relay-suspended", (event, data) => callback(data));
  },
  onRelayReconnecting: (callback) => {
    ipcRenderer.on("relay-reconnecting", (event, data) => callback(data));
  },
  onRelayReconnected: (callback) => {
    ipcRenderer.on("relay-reconnected", (event, data) => callback(data));
  },
});
