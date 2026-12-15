/** System screen: service status, embedded Grafana dashboards and object storage usage. */

import { ChevronDown, ChevronRight, Download, ExternalLink, RefreshCw } from "lucide-react";
import { Fragment, useCallback, useEffect, useState } from "react";
import { api, type Storage, type StorageFile, type SystemLinks } from "../../api/client";
import { Segmented, errorText, useToast } from "../../components/ui";
import { formatBytes, formatDateTime, formatNumber } from "../../lib/format";

const UPLOADS_GROUP = "uploads";
const OTHER_GROUP = "other";

function groupLabel(key: string, title: string | null): string {
  if (title) return title;
  if (key === UPLOADS_GROUP) return "Tệp tải lên chưa thành sách";
  if (key === OTHER_GROUP) return "Khác";
  return `Sách đã xoá (${key})`;
}

function Services({ links, onRefresh }: { links: SystemLinks; onRefresh: () => void }) {
  return (
    <section className="card">
      <div className="card-head">
        <h2 className="card-title">Dịch vụ</h2>
        <button className="btn btn-secondary btn-sm" onClick={onRefresh}>
          <RefreshCw size={15} /> Kiểm tra lại
        </button>
      </div>
      <div className="service-grid">
        {links.links.map((link) => (
          <div className="service" key={link.key}>
            <div className="service-head">
              <strong>{link.label}</strong>
              <span className={`chip ${link.up ? "chip-success" : "chip-danger"}`}>
                {link.up ? "Đang chạy" : "Không chạy"}
              </span>
            </div>
            <div className="small muted">{link.description}</div>
            <a
              className="btn btn-secondary btn-sm"
              href={link.url}
              target="_blank"
              rel="noreferrer"
              aria-disabled={!link.up}
            >
              <ExternalLink size={15} /> Mở tab mới
            </a>
          </div>
        ))}
      </div>
    </section>
  );
}

function Dashboards({ links }: { links: SystemLinks }) {
  const [uid, setUid] = useState(links.dashboards[0].uid);
  const url = `${links.grafana_url}/d/${uid}?${links.dashboard_query}`;
  return (
    <section className="card">
      <div className="card-head">
        <h2 className="card-title">Giám sát</h2>
        <a className="btn btn-secondary btn-sm" href={url} target="_blank" rel="noreferrer">
          <ExternalLink size={15} /> Mở trong Grafana
        </a>
      </div>
      <Segmented
        value={uid}
        onChange={setUid}
        options={links.dashboards.map((item) => ({ value: item.uid, label: item.label }))}
      />
      {!links.grafana_up ? (
        <div className="muted dashboard-off">
          Grafana không chạy. Bật bằng <code>docker compose --profile observability up -d lgtm</code>.
        </div>
      ) : (
        <iframe className="dashboard-frame" title="Grafana" src={url} />
      )}
    </section>
  );
}

function StorageCard({ storage, onRefresh }: { storage: Storage; onRefresh: () => void }) {
  const toast = useToast();
  const [open, setOpen] = useState<string | null>(null);
  const [files, setFiles] = useState<StorageFile[]>([]);

  const toggle = async (key: string, prefix: string | null) => {
    if (open === key || prefix === null) {
      setOpen(null);
      return;
    }
    try {
      setFiles(await api.storageFiles(prefix));
      setOpen(key);
    } catch (error) {
      toast(errorText(error), true);
    }
  };

  return (
    <section className="card">
      <div className="card-head">
        <h2 className="card-title">Lưu trữ</h2>
        <span className="small">
          {formatNumber(storage.objects)} tệp · {formatBytes(storage.bytes)}{" "}
          <button className="icon-btn" onClick={onRefresh} aria-label="Tải lại">
            <RefreshCw size={15} />
          </button>
        </span>
      </div>
      <table className="notes-table">
        <thead>
          <tr>
            <th>Nhóm</th>
            <th className="num">Tệp</th>
            <th className="num">Dung lượng</th>
          </tr>
        </thead>
        <tbody>
          {storage.groups.map((group) => (
            <Fragment key={group.key}>
              <tr className={group.prefix ? "clickable" : undefined} onClick={() => void toggle(group.key, group.prefix)}>
                <td>
                  {group.prefix &&
                    (open === group.key ? <ChevronDown size={15} /> : <ChevronRight size={15} />)}{" "}
                  {groupLabel(group.key, group.title)}
                </td>
                <td className="num">{formatNumber(group.objects)}</td>
                <td className="num">{formatBytes(group.bytes)}</td>
              </tr>
              {open === group.key &&
                files.map((file) => (
                  <tr key={file.key} className="storage-file">
                    <td title={file.key}>
                      <a href={api.storageObjectUrl(file.key)}>
                        <Download size={14} /> {group.prefix ? file.key.slice(group.prefix.length) : file.key}
                      </a>
                    </td>
                    <td className="num small">{formatDateTime(file.modified)}</td>
                    <td className="num">{formatBytes(file.bytes)}</td>
                  </tr>
                ))}
            </Fragment>
          ))}
        </tbody>
      </table>
    </section>
  );
}

export function SystemPage() {
  const toast = useToast();
  const [links, setLinks] = useState<SystemLinks | null>(null);
  const [storage, setStorage] = useState<Storage | null>(null);

  const loadLinks = useCallback(() => {
    api.systemLinks().then(setLinks, (error: unknown) => toast(errorText(error), true));
  }, [toast]);
  const loadStorage = useCallback(() => {
    api.storage().then(setStorage, (error: unknown) => toast(errorText(error), true));
  }, [toast]);

  useEffect(() => {
    loadLinks();
    loadStorage();
  }, [loadLinks, loadStorage]);

  return (
    <main className="page">
      <h1 className="page-title">Hệ thống</h1>
      <p className="page-sub">Trạng thái các dịch vụ, dashboard giám sát và dung lượng kho lưu trữ.</p>
      {links && <Services links={links} onRefresh={loadLinks} />}
      {links && <Dashboards links={links} />}
      {storage && <StorageCard storage={storage} onRefresh={loadStorage} />}
    </main>
  );
}
