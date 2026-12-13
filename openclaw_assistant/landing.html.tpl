<!doctype html>
<html lang="zh-Hant-TW">
<head>
  <meta charset="utf-8">
  <meta name="viewport" content="width=device-width, initial-scale=1">
  <title>OpenClaw Assistant－流浪翰自製加強版</title>
  <style>
    body{font-family:system-ui,-apple-system,Segoe UI,Roboto,Ubuntu,Cantarell,Noto Sans,sans-serif;margin:0;padding:16px;background:#0b0f14;color:#e6edf3}
    a,button{font:inherit}
    .card{max-width:1100px;margin:0 auto;background:#111827;border:1px solid #1f2937;border-radius:12px;padding:16px}
    .row{display:flex;gap:12px;flex-wrap:wrap;align-items:center}
    .btn{background:#2563eb;color:white;border:0;border-radius:10px;padding:10px 14px;cursor:pointer;text-decoration:none;display:inline-block;font-size:14px}
    .btn.secondary{background:#334155}
    .btn.green{background:#059669}
    .btn.amber{background:#d97706}
    .btn:hover{filter:brightness(1.15)}
    .muted{color:#9ca3af;font-size:14px}
    .term{margin-top:14px;height:60vh;min-height:360px;border:1px solid #1f2937;border-radius:10px;overflow:hidden}
    iframe{width:100%;height:100%;border:0;background:black}
    code{background:#0b1220;padding:2px 6px;border-radius:6px;font-size:13px}
    .status-grid{display:grid;grid-template-columns:repeat(auto-fit,minmax(220px,1fr));gap:10px;margin:12px 0}
    .status-item{padding:10px 14px;border-radius:10px;background:#0d1117;border:1px solid #1f2937;font-size:14px;display:flex;align-items:center;gap:8px}
    .status-item .icon{font-size:18px;flex-shrink:0}
    .banner{padding:12px 16px;border-radius:10px;margin:10px 0;font-size:14px;line-height:1.5}
    .banner a{color:#bfdbfe}
    .banner.info{background:#1e3a5f;border:1px solid #2563eb}
    .banner.warn{background:#422006;border:1px solid #d97706}
    .banner.error{background:#3b0d0d;border:1px solid #dc2626}
    .banner.success{background:#052e16;border:1px solid #059669}
    .wizard{background:#0d1117;border:1px solid #1f2937;border-radius:10px;padding:14px;margin:12px 0}
    .wizard h3{margin:0 0 8px;font-size:15px}
    .wizard ol{margin:6px 0;padding-left:22px;font-size:14px;line-height:1.8}
    .wizard code{font-size:12px}
    details{margin:8px 0}
    details>summary{cursor:pointer;font-size:14px;color:#60a5fa;font-weight:500}
    details>summary:hover{text-decoration:underline}
    .hidden{display:none}
    .badge{display:inline-block;padding:2px 8px;border-radius:6px;font-size:12px;font-weight:600;vertical-align:middle}
    .badge.secure{background:#059669;color:#fff}
    .badge.insecure{background:#dc2626;color:#fff}
    .badge.mode{background:#2563eb;color:#fff}
  </style>
</head>
<body>
  <div class="card">
    <h2 style="margin:0 0 4px 0">OpenClaw Assistant－流浪翰自製加強版</h2>
    <div style="margin-bottom:10px">
      <span class="badge mode" id="modeBadge">__ACCESS_MODE_LABEL__</span>
      <span class="badge" id="secureBadge"></span>
    </div>

    <!-- ==================== STATUS GRID ==================== -->
    <div class="status-grid">
      <div class="status-item" id="statusGateway">
        <span class="icon">⏳</span>
        <span>正在檢查 Gateway 連線⋯⋯</span>
      </div>
      <div class="status-item" id="statusSecure">
        <span class="icon">🔒</span>
        <span>正在檢查瀏覽器的安全環境⋯⋯</span>
      </div>
      <div class="status-item" id="statusAccess">
        <span class="icon">📡</span>
        <span>存取模式　<b>__ACCESS_MODE_LABEL__</b></span>
      </div>
      <div class="status-item" id="statusDisk">
        <span class="icon" id="diskIcon">💾</span>
        <span id="diskText">正在取得磁碟用量⋯⋯</span>
      </div>
      <div class="status-item" id="statusResources">
        <span class="icon">⚙️</span>
        <span>資源模式　<b>__RESOURCE_PROFILE__</b>（Node.js 堆積記憶體__NODE_HEAP__）</span>
      </div>
    </div>

    <!-- ==================== ACTION BUTTONS ==================== -->
    <div class="row" style="margin-bottom:6px">
      <a class="btn" id="gwbtn" href="__GATEWAY_PUBLIC_URL____GW_PUBLIC_URL_PATH__?token=__GATEWAY_TOKEN__" target="_blank" rel="noopener noreferrer">開啟 Gateway 網頁介面</a>
      <a class="btn secondary" href="./terminal/" target="_self">開啟全頁終端機</a>
      <a class="btn secondary" href="./diagnostics.html">健康與診斷</a>
      <a class="btn green hidden" id="certBtn" href="" target="_blank" rel="noopener noreferrer">下載 CA 憑證</a>
    </div>

    <!-- ==================== MIGRATION BANNER ==================== -->
    <div class="banner warn hidden" id="migrationBanner">
      <b>建議用 HTTPS 存取 Gateway。</b>
      若要使用內建的 HTTPS 代理，請在附加元件設定中將 <code>access_mode</code> 設為 <code>lan_https</code>，再重新啟動附加元件。
    </div>

    <!-- ==================== LOW DISK SPACE BANNER ==================== -->
    <div class="banner warn hidden" id="diskBanner">
      <b id="diskBannerTitle">磁碟空間不足</b>。<span id="diskBannerText"></span><br>
      空間不足時，附加元件可能無法更新，Docker 映像也可能建置失敗。可在終端機執行 <code>oc-cleanup</code> 查看可清理的項目。
      如需清理主機上的 Docker 映像，請先確認要保留哪些版本，再參考
      <a href="https://github.com/eric2100/OpenClawHomeAssistant/blob/candidate/DOCS.md#disk-space-running-low--no-space-left-on-device" target="_blank" rel="noopener noreferrer">磁碟清理說明</a>。
    </div>

    <!-- ==================== ERROR BANNER (populated by JS) ==================== -->
    <div class="banner error hidden" id="errorBanner"></div>

    <!-- ==================== SUCCESS BANNER ==================== -->
    <div class="banner success hidden" id="successBanner"></div>

    <!-- ==================== ACCESS WIZARD ==================== -->
    <div class="wizard hidden" id="wizard">
      <h3>存取設定指南</h3>
      <div id="wizardContent"></div>
    </div>

    <!-- ==================== TIPS ==================== -->
    <details>
      <summary>使用提示與權杖</summary>
      <div class="muted" style="margin-top:6px">
        Gateway 網頁介面會另開分頁，以避開 Ingress 的代理相容性問題。
        如果按鈕開錯網址，請在附加元件設定修改 <code>gateway_public_url</code>。
      </div>
      <div class="muted" style="margin-top:6px">
        如果 Gateway 顯示「未授權」（<code>Unauthorized</code>），可在自己的終端機執行下方指令查詢權杖。<br>
        <code>jq -r '.gateway.auth.token' /config/.openclaw/openclaw.json</code><br>
        <small>從 OpenClaw v2026.2.22 起，<code>openclaw config get</code> 會遮蔽權杖。請用上方指令讀取設定檔。</small>
      </div>
    </details>

    <!-- ==================== PROXY RECIPES ==================== -->
    <details>
      <summary>用 MCP 控制 Home Assistant</summary>
      <div style="margin-top:8px;font-size:13px;color:#9ca3af;line-height:1.7">
        <p>MCP（模型情境協定）讓 OpenClaw 能操作 Home Assistant 的實體、服務及自動化。</p>

        <b>自動設定（建議）</b>
        <ol style="margin:4px 0;padding-left:22px;line-height:1.8">
          <li>在 Home Assistant 開啟個人資料，找到「長效存取權杖」，選擇「建立權杖」。</li>
          <li>回到附加元件的「設定」，把權杖貼到 <code>homeassistant_token</code>。</li>
          <li>啟用 <code>auto_configure_mcp</code>。</li>
          <li>重新啟動附加元件，系統就會自動設定 MCP。</li>
        </ol>

        <b>在終端機手動設定</b>
        <pre style="background:#0b1220;padding:8px;border-radius:6px;overflow-x:auto;font-size:12px">mcporter config add HA "http://localhost:8123/api/mcp" \
  --header "Authorization=Bearer YOUR_LONG_LIVED_TOKEN" \
  --scope home</pre>

        <p>若升級後 OpenClaw 仍顯示舊的 Home Assistant 資料，請執行下方指令更新。</p>
        <pre style="background:#0b1220;padding:8px;border-radius:6px;overflow-x:auto;font-size:12px">mcporter call home-assistant.GetLiveContext</pre>

        <p>首次設定可選用支援 MCP 的模型，例如 Gemini 3.1 Pro、Claude Sonnet 4 或 GPT-4.1。設定完成後，再依需求選擇模型。</p>
      </div>
    </details>

    <details>
      <summary>反向代理設定範例（NPM／Caddy／Traefik／Tailscale）</summary>
      <div style="margin-top:8px;font-size:13px;color:#9ca3af;line-height:1.7">

        <b>Nginx Proxy Manager (NPM)</b>
        <pre style="background:#0b1220;padding:8px;border-radius:6px;overflow-x:auto;font-size:12px">後端通訊協定　http
轉送位址　&lt;HA-IP&gt;:18789
啟用 WebSocket
SSL 分頁　申請 Let's Encrypt 憑證，或選擇自己的憑證</pre>

        <b>Caddy</b>
        <pre style="background:#0b1220;padding:8px;border-radius:6px;overflow-x:auto;font-size:12px">openclaw.example.com {
    reverse_proxy &lt;HA-IP&gt;:18789
}</pre>

        <b>Traefik（Docker 標籤）</b>
        <pre style="background:#0b1220;padding:8px;border-radius:6px;overflow-x:auto;font-size:12px">- "traefik.http.routers.openclaw.rule=Host(`openclaw.example.com`)"
- "traefik.http.routers.openclaw.tls.certresolver=le"
- "traefik.http.services.openclaw.loadbalancer.server.port=18789"</pre>

        <b>Tailscale HTTPS</b>
        <pre style="background:#0b1220;padding:8px;border-radius:6px;overflow-x:auto;font-size:12px"># 1. 在附加元件設定將 access_mode 設為 tailnet_https
# 2. 到 Tailnet 管理介面的 DNS → HTTPS Certificates 啟用憑證
# 3. 在 Home Assistant 主機上執行 tailscale cert &lt;machine-name&gt;.ts.net
# 4. 將 gateway_public_url 設為 https://&lt;machine-name&gt;.ts.net:18789</pre>
      </div>
    </details>

    <!-- ==================== TERMINAL ==================== -->
    <div class="term">
      <iframe src="./terminal/" title="網頁終端機"></iframe>
    </div>
  </div>

  <!-- ==================== CLIENT-SIDE LOGIC ==================== -->
  <script>
  (function() {
    const ACCESS_MODE = '__ACCESS_MODE__';
    const HTTPS_PORT = '__HTTPS_PORT__';
    const GW_PUBLIC_URL = '__GATEWAY_PUBLIC_URL__';

    const $ = id => document.getElementById(id);

    // ---------- Secure context detection ----------
    const isSecure = window.isSecureContext;
    const secureBadge = $('secureBadge');
    const statusSecure = $('statusSecure');
    if (isSecure) {
      secureBadge.textContent = '安全';
      secureBadge.className = 'badge secure';
      statusSecure.innerHTML = '<span class="icon">✅</span><span>瀏覽器安全環境已啟用</span>';
    } else {
      secureBadge.textContent = '非安全環境';
      secureBadge.className = 'badge insecure';
      statusSecure.innerHTML = '<span class="icon">❌</span><span>建議使用 HTTPS，保護 Gateway 權杖</span>';
    }

    // ---------- Gateway health check ----------
    (async function checkGateway() {
      const statusEl = $('statusGateway');
      try {
        const url = GW_PUBLIC_URL
          ? GW_PUBLIC_URL.replace(/\/$/, '') + '/api/health'
          : '/api/health'; // fallback to relative (only works if proxied)
        const r = await fetch(url, { mode: 'no-cors', cache: 'no-store' }).catch(() => null);
        if (r && (r.ok || r.type === 'opaque')) {
          statusEl.innerHTML = '<span class="icon">✅</span><span>Gateway 連線測試通過</span>';
        } else {
          statusEl.innerHTML = '<span class="icon">⚠️</span><span>目前連不到 Gateway，服務可能還在啟動</span>';
        }
      } catch {
        statusEl.innerHTML = '<span class="icon">❌</span><span>無法連到 Gateway</span>';
      }
    })();

    // ---------- Error translation ----------
    const ERROR_MAP = {
      'control ui requires device identity': {
        friendly: '瀏覽器的裝置身分驗證未通過。',
        fix: ACCESS_MODE === 'lan_https'
          ? '請用上方按鈕開啟 Gateway 的 HTTPS 網址，並在這台裝置安裝 CA 憑證。'
          : '請先檢查存取設定。若要使用內建 HTTPS 代理，請在附加元件設定將 <code>access_mode</code> 設為 <code>lan_https</code>，再重新啟動。'
      },
      'requires secure context': {
        friendly: '瀏覽器回報目前不是安全環境。',
        fix: '請改用附加元件提供的 HTTPS 網址，或使用已設定 TLS 的反向代理。'
      },
      'pairing required': {
        friendly: '這個瀏覽器需要先和 Gateway 配對。',
        fix: '請在終端機執行 <code>openclaw devices list</code>，再用 <code>openclaw devices approve &lt;requestId&gt;</code> 核准自己的裝置。'
      },
      'origin not allowed': {
        friendly: '目前的網頁來源不在 Gateway 的允許清單。',
        fix: ACCESS_MODE === 'lan_https'
          ? '請重新啟動附加元件。它會依目前的區域網路 IP 位址更新 <code>controlUi.allowedOrigins</code>。'
          : '請手動加入自己的網頁來源：<code>openclaw config set gateway.controlUi.allowedOrigins \'["https://YOUR_IP:18789"]\'</code>。'
      },
      '1008': {
        friendly: 'WebSocket 已中斷（1008）。',
        fix: '請確認已使用 HTTPS 連線，再查看附加元件記錄中的詳細原因，例如裝置身分、網頁來源或配對。'
      }
    };

    // Expose for manual use: translateError('1008')
    window.translateError = function(rawError) {
      const lower = (rawError || '').toLowerCase();
      for (const [pattern, info] of Object.entries(ERROR_MAP)) {
        if (lower.includes(pattern)) {
          return info;
        }
      }
      return null;
    };

    // ---------- Migration banner ----------
    if (ACCESS_MODE === 'custom') {
      $('migrationBanner').classList.remove('hidden');
    }

    // ---------- Disk space monitoring ----------
    function formatDiskSize(bytes) {
      const units = ['B', 'KiB', 'MiB', 'GiB', 'TiB', 'PiB'];
      let unit = 0;
      while (bytes >= 1024 && unit < units.length - 1) {
        bytes /= 1024;
        unit++;
      }
      return `${Number(bytes.toFixed(1))} ${units[unit]}`;
    }

    async function refreshDisk() {
      let disk;
      const controller = new AbortController();
      const timeout = setTimeout(() => controller.abort(), 5000);
      try {
        const response = await fetch('./disk-status.json', {
          cache: 'no-store', signal: controller.signal,
        });
        const sample = response.ok ? await response.json() : null;
        const serverTime = Date.parse(response.headers.get('Date'));
        const now = (Number.isFinite(serverTime) ? serverTime : Date.now()) / 1000;
        if (sample && Number.isInteger(sample.percent) && sample.percent >= 0 && sample.percent <= 100 &&
            Number.isFinite(sample.sampled_at) && Math.abs(now - sample.sampled_at) <= 60 &&
            sample.total_bytes > 0 &&
            [sample.total_bytes, sample.used_bytes, sample.available_bytes].every(
              size => Number.isFinite(size) && size >= 0)) {
          disk = sample;
        }
      } catch {
        // A failed refresh leaves no current reading to show.
      } finally {
        clearTimeout(timeout);
      }

      const warning = disk?.percent >= 75;
      const critical = disk?.percent >= 90;
      $('diskBanner').classList.toggle('hidden', !warning);
      $('statusDisk').style.borderColor = critical ? '#dc2626' : warning ? '#d97706' : '';
      if (!disk) {
        $('diskIcon').textContent = '💾';
        $('diskText').textContent = '暫時無法取得磁碟用量';
        return;
      }

      const total = formatDiskSize(disk.total_bytes);
      const used = formatDiskSize(disk.used_bytes);
      const available = formatDiskSize(disk.available_bytes);
      $('diskIcon').textContent = critical ? '🔴' : warning ? '🟡' : '🟢';
      $('diskText').textContent = `磁碟已用 ${used}／${total}（${disk.percent}%），剩餘 ${available}`;
      if (warning) {
        $('diskBannerTitle').textContent = critical ? '磁碟空間不足' : '磁碟用量偏高';
        $('diskBannerText').textContent =
          `磁碟已用 ${disk.percent}%。總容量 ${total}，剩餘 ${available}。`;
      }
    }
    refreshDisk();
    setInterval(refreshDisk, 15000);

    // ---------- CA certificate download ----------
    if (ACCESS_MODE === 'lan_https' && HTTPS_PORT) {
      const certBtn = $('certBtn');
      // Build cert URL relative to the gateway's HTTPS port
      const host = window.location.hostname || 'homeassistant.local';
      certBtn.href = 'https://' + host + ':' + HTTPS_PORT + '/cert/ca.crt';
      certBtn.classList.remove('hidden');
    }

    // ---------- Access wizard ----------
    const wizardEl = $('wizard');
    const wizardContent = $('wizardContent');

    if (ACCESS_MODE === 'lan_https') {
      wizardEl.classList.remove('hidden');
      wizardContent.innerHTML = `
        <div class="banner success">內建 HTTPS 代理已啟用，連接埠為 <b>${HTTPS_PORT}</b>。</div>
        <ol>
          <li>點上方的「開啟 Gateway 網頁介面」，瀏覽器會使用 HTTPS。</li>
          <li>如果瀏覽器顯示憑證警告，請先確認網址是自己的 Gateway，再安裝 CA 憑證。</li>
          <li>手機或平板只需設定一次。先點「下載 CA 憑證」，再依裝置的步驟安裝。
            <ul style="margin:4px 0;padding-left:18px">
              <li><b>Android</b>：在設定的「安全性」中選擇「安裝憑證」→「CA 憑證」，再選下載的檔案。</li>
              <li><b>iOS</b>：開啟 <code>.crt</code> 並安裝描述檔，再到「設定 → 一般 → 關於本機 → 憑證信任設定」啟用信任。</li>
            </ul>
            安裝並信任 CA 後，瀏覽器就能驗證由這個 CA 簽發的 Gateway 憑證。
          </li>
        </ol>`;
    } else if (ACCESS_MODE === 'lan_reverse_proxy') {
      wizardEl.classList.remove('hidden');
      wizardContent.innerHTML = `
        <ol>
          <li>在 NPM、Caddy 或 Traefik 接收 HTTPS，再用 HTTP 轉送到 <code>&lt;HA-IP&gt;:__GATEWAY_PORT__</code>。</li>
          <li>將 <code>gateway_public_url</code> 設為你對外使用的 HTTPS 網址，例如 <code>https://openclaw.example.com</code>。</li>
          <li>在 <code>gateway_trusted_proxies</code> 填入反向代理伺服器的 IP 位址或 CIDR 網段。</li>
          <li>重新啟動附加元件。下方「反向代理設定範例」有可參考的設定。</li>
        </ol>`;
    } else if (ACCESS_MODE === 'tailnet_https') {
      wizardEl.classList.remove('hidden');
      wizardContent.innerHTML = `
        <ol>
          <li>確認 Home Assistant 主機和目前這台裝置都有安裝 Tailscale。</li>
          <li>到 Tailnet 管理介面的「DNS → HTTPS Certificates」啟用 HTTPS 憑證。</li>
          <li>在 Home Assistant 主機上執行 <code>tailscale cert &lt;machine-name&gt;.ts.net</code>。</li>
          <li>將 <code>gateway_public_url</code> 設為 <code>https://&lt;machine-name&gt;.ts.net:18789</code>。</li>
          <li>重新啟動附加元件。</li>
        </ol>`;
    } else if (ACCESS_MODE === 'local_only') {
      wizardEl.classList.remove('hidden');
      wizardContent.innerHTML = `
        <div class="banner info">Gateway 只接受本機連線。請使用內嵌終端機或 Home Assistant Ingress。</div>
        <p style="font-size:14px;">若要從手機或其他裝置連線，請在附加元件設定中將 <code>access_mode</code> 改為 <code>lan_https</code>。</p>`;
    } else if (ACCESS_MODE === 'custom' && !isSecure) {
      wizardEl.classList.remove('hidden');
      wizardContent.innerHTML = `
        <div class="banner warn">目前使用自訂設定，瀏覽器沒有進入安全環境。建議改用 HTTPS，以免 Gateway 權杖經由未加密的連線傳送。</div>
        <p style="font-size:14px">在附加元件的「設定」頁面選擇 <code>access_mode</code>。</p>
        <ul style="font-size:14px;line-height:1.8;padding-left:22px">
          <li>要用內建 HTTPS 代理，選 <code>lan_https</code>。</li>
          <li>已有 NPM、Caddy 或 Traefik，選 <code>lan_reverse_proxy</code>。</li>
          <li>使用 Tailscale，選 <code>tailnet_https</code>。</li>
        </ul>`;
    }

  })();
  </script>
</body>
</html>
