/** Settings screen: local runtime, cloud API and default model. */

import { Loader2 } from "lucide-react";
import { useEffect, useState } from "react";
import {
  api,
  type CloudLimit,
  type ConnectionResult,
  type ProbeResult,
  type ProfileKey,
  type Settings,
  type Usage,
} from "../../api/client";
import { ConfirmDialog, Segmented, errorText, useToast } from "../../components/ui";
import { formatDuration, formatNumber } from "../../lib/format";

const USAGE_DAYS = 30;

type Runtime = "ollama" | "vllm";

const CLOUD_LIMITS: { key: CloudLimit; label: string; hint: string }[] = [
  { key: "concurrency", label: "Batch song song", hint: "Batch dịch và request chuẩn bị mỗi cuốn; áp dụng cho sách bắt đầu sau khi lưu" },
  { key: "requests_per_minute", label: "Request mỗi phút", hint: "Theo hạn mức của nhà cung cấp" },
  { key: "tokens_per_minute", label: "Token mỗi phút", hint: "Vào cộng ra, theo hạn mức của nhà cung cấp" },
];

function ConnectionChip({ result, configured }: { result: ConnectionResult | null; configured: boolean }) {
  if (!configured) return <span className="chip chip-neutral">Chưa cấu hình</span>;
  if (result === null) return <span className="chip chip-neutral">Chưa kiểm tra</span>;
  return result.ok ? (
    <span className="chip chip-success">Đã kết nối</span>
  ) : (
    <span className="chip chip-danger">Không kết nối được</span>
  );
}

function ProbePanel({
  profile,
  endpoint,
  apiKey,
  onUse,
}: {
  profile: ProfileKey;
  endpoint: { base_url: string; model: string };
  apiKey: string;
  onUse: (concurrency: number) => void;
}) {
  const toast = useToast();
  const [running, setRunning] = useState(false);
  const [result, setResult] = useState<ProbeResult | null>(null);

  const run = async () => {
    setRunning(true);
    setResult(null);
    try {
      setResult(await api.probeConcurrency(profile, endpoint.base_url, endpoint.model, apiKey || null));
    } catch (error) {
      toast(errorText(error), true);
    } finally {
      setRunning(false);
    }
  };

  return (
    <div className="probe">
      <button
        className="btn btn-secondary btn-sm"
        disabled={running || !endpoint.base_url || !endpoint.model}
        onClick={() => void run()}
        title="Gửi cùng một đoạn dịch ở mức 1, 2, 4, 8… request cùng lúc và đo tốc độ"
      >
        {running && <Loader2 className="spin" size={15} />}
        {running ? "Đang đo… (có thể mất vài phút)" : "Đo mức song song"}
      </button>
      {result && (
        <>
          <table className="notes-table">
            <thead>
              <tr>
                <th className="num">Song song</th>
                <th className="num">Token/giây</th>
                <th className="num">Thời gian/request</th>
                <th className="num">Lỗi</th>
              </tr>
            </thead>
            <tbody>
              {result.levels.map((level) => (
                <tr key={level.concurrency} title={level.error || undefined}>
                  <td className="num">{level.concurrency}</td>
                  <td className="num">{level.tokens_per_s.toFixed(1)}</td>
                  <td className="num">{level.latency_p50_s.toFixed(1)} s</td>
                  <td className="num">
                    {level.errors}/{level.requests}
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
          {result.suggested !== null ? (
            <button className="btn btn-primary btn-sm" onClick={() => onUse(result.suggested as number)}>
              Dùng mức gợi ý: {result.suggested}
            </button>
          ) : (
            <div className="small muted">Mọi mức đều lỗi; xem lỗi bằng cách rê chuột lên từng dòng.</div>
          )}
        </>
      )}
    </div>
  );
}

export function SettingsPage() {
  const toast = useToast();
  const [settings, setSettings] = useState<Settings | null>(null);
  const [apiKey, setApiKey] = useState("");
  const [localResult, setLocalResult] = useState<ConnectionResult | null>(null);
  const [cloudResult, setCloudResult] = useState<ConnectionResult | null>(null);
  const [testing, setTesting] = useState<ProfileKey | null>(null);
  const [saving, setSaving] = useState(false);
  const [deletingKey, setDeletingKey] = useState(false);

  const test = async (profile: ProfileKey, current: Settings, key: string) => {
    const endpoint =
      profile === "local" ? current.local.runtimes[current.local.runtime] : current.cloud;
    setTesting(profile);
    try {
      const result = await api.testConnection(profile, endpoint.base_url, key || null);
      (profile === "local" ? setLocalResult : setCloudResult)(result);
      if (!result.ok && result.error) toast(result.error, true);
    } catch (error) {
      toast(errorText(error), true);
    } finally {
      setTesting(null);
    }
  };

  useEffect(() => {
    api
      .settings()
      .then((value) => {
        setSettings(value);
        void test("local", value, "");
      })
      .catch((error) => toast(errorText(error), true));
  }, []);

  if (!settings) return <main className="page page-narrow">Đang tải…</main>;

  const runtime = settings.local.runtime;
  const local = settings.local.runtimes[runtime];
  const setLocal = (patch: Partial<{ base_url: string; model: string; concurrency: number }>) =>
    setSettings({
      ...settings,
      local: {
        ...settings.local,
        runtimes: { ...settings.local.runtimes, [runtime]: { ...local, ...patch } },
      },
    });
  const setRuntime = (value: Runtime) => {
    setLocalResult(null);
    setSettings({ ...settings, local: { ...settings.local, runtime: value } });
  };
  const cloudConfigured = Boolean(settings.cloud.base_url && settings.cloud.model);
  const localModels = localResult?.ok ? localResult.models : [];

  const save = async () => {
    setSaving(true);
    try {
      const saved = await api.saveSettings({
        default_profile: settings.default_profile,
        local: settings.local,
        cloud: settings.cloud,
        api_key: apiKey ? apiKey : null,
      });
      setSettings(saved);
      setApiKey("");
      toast("Đã lưu cài đặt");
    } catch (error) {
      toast(errorText(error), true);
    } finally {
      setSaving(false);
    }
  };

  const deleteKey = async () => {
    try {
      const saved = await api.deleteApiKey();
      setSettings({ ...settings, has_api_key: saved.has_api_key });
      setApiKey("");
      setCloudResult(null);
      toast("Đã xoá API key");
    } catch (error) {
      toast(errorText(error), true);
    }
  };

  return (
    <main className="page page-narrow">
      <h1 className="page-title">Cài đặt</h1>
      <p className="page-sub">
        Kết nối model dùng để dịch. Các lựa chọn cho từng cuốn sách nằm ở hộp thoại Thêm sách và
        Xuất PDF.
      </p>

      <section className="card">
        <div className="card-head">
          <h2 className="card-title">AI local</h2>
          <ConnectionChip result={localResult} configured={Boolean(local.base_url)} />
        </div>
        <div className="field">
          <span className="field-label">Runtime</span>
          <Segmented
            value={runtime}
            onChange={setRuntime}
            options={[
              { value: "ollama", label: "Ollama" },
              { value: "vllm", label: "vLLM" },
            ]}
          />
        </div>
        <label className="field">
          <span className="field-label">Địa chỉ API (tương thích OpenAI)</span>
          <input
            className="input"
            value={local.base_url}
            onChange={(e) => {
              setLocalResult(null);
              setLocal({ base_url: e.target.value });
            }}
          />
        </label>
        <label className="field">
          <span className="field-label">Model</span>
          {localModels.length > 0 ? (
            <select className="select" value={local.model} onChange={(e) => setLocal({ model: e.target.value })}>
              {!localModels.includes(local.model) && (
                <option value={local.model}>{local.model || "Chọn model"}</option>
              )}
              {localModels.map((name) => (
                <option key={name} value={name}>
                  {name}
                </option>
              ))}
            </select>
          ) : (
            <input
              className="input"
              placeholder="Tên model, ví dụ qwen3.5:9b"
              value={local.model}
              onChange={(e) => setLocal({ model: e.target.value })}
            />
          )}
          <span className="field-hint">
            Bấm Kiểm tra kết nối để lấy danh sách model đang chạy. Khi lưu, mọi sách dùng AI local
            chuyển sang runtime và model này.
          </span>
        </label>
        <label className="field">
          <span className="field-label">Batch song song</span>
          <input
            className="input"
            type="number"
            min={1}
            value={local.concurrency}
            onChange={(e) => setLocal({ concurrency: e.target.valueAsNumber })}
          />
          <span className="field-hint">
            Batch dịch và request chuẩn bị gửi cùng lúc cho mỗi cuốn; áp dụng cho sách bắt đầu sau khi lưu.
          </span>
        </label>
        <ProbePanel
          profile="local"
          endpoint={local}
          apiKey=""
          onUse={(concurrency) => setLocal({ concurrency })}
        />
        <button
          className="btn btn-secondary"
          disabled={testing !== null}
          onClick={() => void test("local", settings, "")}
        >
          {testing === "local" && <Loader2 className="spin" size={16} />}
          Kiểm tra kết nối
        </button>
      </section>

      <section className="card">
        <div className="card-head">
          <h2 className="card-title">Cloud API</h2>
          <ConnectionChip result={cloudResult} configured={cloudConfigured} />
        </div>
        <div className="row">
          <label className="field">
            <span className="field-label">Địa chỉ API</span>
            <input
              className="input"
              placeholder="https://…/v1"
              value={settings.cloud.base_url}
              onChange={(e) => setSettings({ ...settings, cloud: { ...settings.cloud, base_url: e.target.value } })}
            />
          </label>
          <label className="field">
            <span className="field-label">Model</span>
            <input
              className="input"
              placeholder="Tên model"
              list="cloud-models"
              value={settings.cloud.model}
              onChange={(e) => setSettings({ ...settings, cloud: { ...settings.cloud, model: e.target.value } })}
            />
            <datalist id="cloud-models">
              {cloudResult?.models.map((name) => <option key={name} value={name} />)}
            </datalist>
          </label>
        </div>
        <label className="field">
          <span className="field-label">API key</span>
          <input
            className="input"
            type="password"
            autoComplete="off"
            placeholder={settings.has_api_key ? "Đã lưu một API key" : "Dán API key"}
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
          />
          <span className="field-hint">Lưu cục bộ trên máy này, không hiển thị lại sau khi lưu.</span>
        </label>
        {settings.has_api_key && (
          <button className="btn btn-secondary btn-sm" style={{ marginBottom: 16 }} onClick={() => setDeletingKey(true)}>
            Xoá API key đã lưu
          </button>
        )}
        <div className="row">
          {CLOUD_LIMITS.map(({ key, label, hint }) => (
            <label className="field" key={key}>
              <span className="field-label">{label}</span>
              <input
                className="input"
                type="number"
                min={1}
                value={settings.cloud[key]}
                onChange={(e) =>
                  setSettings({ ...settings, cloud: { ...settings.cloud, [key]: e.target.valueAsNumber } })
                }
              />
              <span className="field-hint">{hint}</span>
            </label>
          ))}
        </div>
        <ProbePanel
          profile="cloud"
          endpoint={settings.cloud}
          apiKey={apiKey}
          onUse={(concurrency) => setSettings({ ...settings, cloud: { ...settings.cloud, concurrency } })}
        />
        <button
          className="btn btn-secondary"
          disabled={testing !== null || !settings.cloud.base_url}
          onClick={() => void test("cloud", settings, apiKey)}
        >
          {testing === "cloud" && <Loader2 className="spin" size={16} />}
          Kiểm tra kết nối
        </button>
      </section>

      <section className="card">
        <div className="card-head">
          <h2 className="card-title">Mặc định</h2>
        </div>
        <label className="field" style={{ marginBottom: 0 }}>
          <span className="field-label">Model chọn sẵn khi thêm sách</span>
          <select
            className="select"
            value={settings.default_profile}
            onChange={(e) => setSettings({ ...settings, default_profile: e.target.value as ProfileKey })}
          >
            <option value="local">AI local · {runtime === "ollama" ? "Ollama" : "vLLM"}</option>
            <option value="cloud" disabled={!cloudConfigured}>
              Cloud API{cloudConfigured ? "" : " (chưa cấu hình)"}
            </option>
          </select>
        </label>
      </section>

      <div style={{ display: "flex", justifyContent: "flex-end", marginBottom: 20 }}>
        <button className="btn btn-primary" disabled={saving} onClick={() => void save()}>
          {saving && <Loader2 className="spin" size={16} />}
          Lưu thay đổi
        </button>
      </div>

      <UsageCard />
      {deletingKey && (
        <ConfirmDialog
          title="Xoá API key?"
          message="Sách dùng Cloud API sẽ không dịch được cho tới khi bạn nhập key mới."
          confirmLabel="Xoá key"
          danger
          onConfirm={() => void deleteKey()}
          onClose={() => setDeletingKey(false)}
        />
      )}
    </main>
  );
}

function UsageCard() {
  const toast = useToast();
  const [usage, setUsage] = useState<Usage | null>(null);
  useEffect(() => {
    api.usage(USAGE_DAYS).then(setUsage, (error: unknown) => toast(errorText(error), true));
  }, [toast]);
  if (!usage) return null;
  const totals = usage.rows.reduce(
    (sum, row) => ({
      requests: sum.requests + row.requests,
      tokens: sum.tokens + row.tokens_in + row.tokens_out,
      cost: sum.cost + row.cost_usd,
    }),
    { requests: 0, tokens: 0, cost: 0 },
  );
  const { pending, oldest_age_s: oldest } = usage.outbox;
  return (
    <section className="card">
      <div className="card-head">
        <h2 className="card-title">Mức sử dụng model · {usage.days} ngày</h2>
        <span className="small">
          {formatNumber(totals.requests)} lượt gọi · {formatNumber(totals.tokens)} token · ${totals.cost.toFixed(2)}
        </span>
      </div>
      {usage.rows.length === 0 ? (
        <div className="muted">Chưa có số liệu.</div>
      ) : (
        <table className="notes-table">
          <thead>
            <tr>
              <th>Ngày</th>
              <th>Model</th>
              <th className="num">Lượt gọi</th>
              <th className="num">Token vào</th>
              <th className="num">Token ra</th>
              <th className="num">Chi phí</th>
            </tr>
          </thead>
          <tbody>
            {usage.rows.map((row) => (
              <tr key={`${row.day}-${row.profile}-${row.model}`}>
                <td>{row.day}</td>
                <td>
                  {row.model} <span className="muted">· {row.profile === "local" ? "local" : "cloud"}</span>
                </td>
                <td className="num">{formatNumber(row.requests)}</td>
                <td className="num">{formatNumber(row.tokens_in)}</td>
                <td className="num">{formatNumber(row.tokens_out)}</td>
                <td className="num">${row.cost_usd.toFixed(2)}</td>
              </tr>
            ))}
          </tbody>
        </table>
      )}
      <div className="field-hint" style={{ marginTop: 12 }}>
        {pending === 0
          ? "Mọi sự kiện đã được gửi lên Kafka."
          : `${formatNumber(pending)} sự kiện chờ gửi lên Kafka${
              oldest !== null ? `, cũ nhất ${formatDuration(oldest)} trước` : ""
            }.`}
      </div>
    </section>
  );
}
