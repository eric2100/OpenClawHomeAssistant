import json
import os
import re
import subprocess
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch

from openclaw_assistant import render_nginx


ROOT = Path(__file__).resolve().parents[1]
ADDON = ROOT / "openclaw_assistant"

# Exercise the actual page script without a network or a browser dependency in CI.
PAGE_SCRIPT_PROBE = """
const fs = require("node:fs");
const vm = require("node:vm");
const { code, secure, response } = JSON.parse(fs.readFileSync(0, "utf8"));
const elements = {};
const window = { isSecureContext: secure, location: { hostname: "ha.example.test" } };
const document = {
  getElementById(id) {
    return elements[id] ??= {
      style: {}, classList: { remove() { elements[id].visible = true; } }
    };
  }
};
const fetch = () => {
  if (response === "throw") throw Error("Probe failed");
  if (response === "reject") return Promise.reject(Error("Offline"));
  return Promise.resolve({ ok: response === "ok", type: response });
};
vm.runInNewContext(code, { window, document, fetch, URL });
setImmediate(() => {
  const errors = [
    "control ui requires device identity", "requires secure context",
    "pairing required", "origin not allowed", "1008",
  ].map(window.translateError);
  console.log(JSON.stringify({ elements, errors }));
});
"""


def render_page(directory, **settings):
    def nginx_path(name):
        path = Path(name)
        if path.suffix == ".tpl":
            return ADDON / path.name
        return directory / path.relative_to("/etc/nginx")

    defaults = {"GW_PUBLIC_URL": "https://gateway.example.test",
                "GATEWAY_INTERNAL_PORT": "18790", "GW_TOKEN": "fixture-token"}
    with patch.object(render_nginx, "Path", side_effect=nginx_path):
        with patch.dict(os.environ, {**defaults, **settings}, clear=True):
            render_nginx.main()
    return (directory / "html/index.html").read_text()


class TerminalLocalizationTests(unittest.TestCase):
    def render(self, **settings):
        with tempfile.TemporaryDirectory() as directory:
            return render_page(Path(directory), **settings)

    def probe(self, markup, *, secure=True, response="ok"):
        code = re.search(r"<script>(.*?)</script>", markup, re.S)[1]
        result = subprocess.run(
            ["node", "-e", PAGE_SCRIPT_PROBE],
            input=json.dumps({"code": code, "secure": secure, "response": response}),
            capture_output=True, text=True, check=True,
        )
        return json.loads(result.stdout)

    def test_static_controls_and_help_use_taiwan_traditional_chinese(self):
        page = self.render()
        for text in ('lang="zh-Hant-TW"', "開啟 Gateway 網頁介面", "開啟全頁終端機",
                     "下載 CA 憑證", "使用提示與權杖", "用 MCP 控制 Home Assistant",
                     "反向代理設定範例", 'title="網頁終端機"', "正在檢查 Gateway 連線",
                     "正在檢查瀏覽器的安全環境"):
            self.assertIn(text, page)
        self.assertIn("https://gateway.example.test/?token=fixture-token", page)
        self.assertIn("jq -r '.gateway.auth.token' /config/.openclaw/openclaw.json", page)
        self.assertIn("mcporter call home-assistant.GetLiveContext", page)
        self.assertIn("traefik.http.services.openclaw.loadbalancer.server.port=18789", page)
        for old in ("Migration notice", "docker image prune -a", "Protection Mode off",
                    "Click <b>Advanced → Proceed", "Plain HTTP LAN access no longer works",
                    "dangerouslyDisableDeviceAuth"):
            self.assertNotIn(old, page)

    def test_all_access_modes_keep_config_keys_and_localize_the_guide(self):
        for mode, label, guide in (
                ("local_only", "僅限本機", "只接受本機連線"),
                ("lan_https", "區域網路 HTTPS", "內建 HTTPS 代理已啟用"),
                ("lan_reverse_proxy", "區域網路反向代理", "轉送到"),
                ("tailnet_https", "Tailscale HTTPS", "啟用 HTTPS 憑證"),
                ("custom", "自訂", "目前使用自訂設定")):
            with self.subTest(mode=mode):
                page = self.render(ACCESS_MODE=mode, ENABLE_HTTPS_PROXY=str(mode == "lan_https").lower(),
                                   HTTPS_PROXY_PORT="18789")
                self.assertIn(f"const ACCESS_MODE = '{mode}'", page)
                self.assertIn(f'id="modeBadge">{label}<', page)
                elements = self.probe(page, secure=False)["elements"]
                self.assertIn(guide, elements["wizardContent"]["innerHTML"])
                if mode == "lan_reverse_proxy":
                    self.assertIn("&lt;HA-IP&gt;:18790", elements["wizardContent"]["innerHTML"])
                if mode == "lan_https":
                    self.assertEqual(elements["certBtn"]["href"], "https://ha.example.test:18789/cert/ca.crt")
                else:
                    self.assertNotIn("certBtn", elements)

    def test_runtime_status_and_error_help_are_localized(self):
        for secure, response, expected in (
                (True, "ok", "Gateway 連線測試通過"),
                (False, "opaque", "Gateway 連線測試通過"),
                (True, "reject", "服務可能還在啟動"),
                (True, "throw", "無法連到 Gateway")):
            with self.subTest(secure=secure, response=response):
                output = self.probe(self.render(), secure=secure, response=response)
                elements = output["elements"]
                self.assertIn(expected, elements["statusGateway"]["innerHTML"])
                self.assertEqual(elements["secureBadge"]["textContent"], "安全" if secure else "非安全環境")
                for error in output["errors"]:
                    self.assertRegex(error["friendly"], r"[\u4e00-\u9fff]")
                    self.assertRegex(error["fix"], r"[\u4e00-\u9fff]")
                self.assertIn("openclaw devices approve", output["errors"][2]["fix"])

    def test_disk_and_heap_values_and_unavailable_data(self):
        for pct, label, icon in (
                ("74%", "", "🟢"), ("75%", "磁碟用量偏高", "🟡"),
                ("90%", "磁碟空間不足", "🔴")):
            with self.subTest(pct=pct):
                page = self.render(DISK_TOTAL="114G", DISK_USED="102G", DISK_AVAIL="8.1G",
                                   DISK_PCT=pct, RESOURCE_PROFILE="low", NODE_HEAP_MB="512")
                self.assertIn(f"磁碟已用 102G／114G（{pct}），剩餘 8.1G", page)
                self.assertIn("低用量", page)
                self.assertIn("512 MB", page)
                elements = self.probe(page)["elements"]
                self.assertEqual(elements["diskIcon"]["textContent"], icon)
                if label:
                    self.assertIn(pct, elements["diskBannerText"]["textContent"])
                    self.assertEqual(elements["diskBannerTitle"]["textContent"], label)
                else:
                    self.assertNotIn("diskBannerText", elements)
        page = self.render(RESOURCE_PROFILE="high")
        for label in ("暫時無法取得磁碟用量", "高效能", "堆積記憶體不設上限"):
            self.assertIn(label, page)

    def test_full_page_terminal_has_a_localized_title(self):
        self.assertIn('titleFixed=OpenClaw 網頁終端機', (ADDON / "run.sh").read_text())
