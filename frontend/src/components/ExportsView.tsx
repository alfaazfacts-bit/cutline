import React, { useState } from 'react';
import { Download, Film, FolderArchive, Loader2, Play, X } from 'lucide-react';
import { api, formatBytes, formatTime } from '../api';
import type { ExportRecord } from '../types';

interface ExportsViewProps {
  exportsList: ExportRecord[];
  onToast: (msg: string, type?: 'ok' | 'error') => void;
}

export const ExportsView: React.FC<ExportsViewProps> = ({ exportsList, onToast }) => {
  const [preview, setPreview] = useState<ExportRecord | null>(null);
  const [zipping, setZipping] = useState(false);

  const doneExports = exportsList.filter((e) => e.status === 'done');

  const handleBatchZip = async () => {
    if (doneExports.length === 0) return;
    setZipping(true);
    try {
      const pid = doneExports[0].projectId;
      const clipIds = Array.from(new Set(doneExports.filter((e) => e.projectId === pid).map((e) => e.clipId)));
      const blob = await api.batchZip(pid, clipIds);
      const url = URL.createObjectURL(blob);
      const a = document.createElement('a');
      a.href = url;
      a.download = 'cutline-clips.zip';
      a.click();
      URL.revokeObjectURL(url);
      onToast('Downloaded ZIP archive');
    } catch (e: unknown) {
      onToast(e instanceof Error ? e.message : 'ZIP download failed', 'error');
    } finally {
      setZipping(false);
    }
  };

  return (
    <main className="exports-page">
      <div className="exports-inner">
        <div className="library-header">
          <div>
            <h1 className="library-title" style={{ fontSize: 26 }}>Exports</h1>
            <p className="library-sub" style={{ fontSize: 14 }}>
              Watermark-free MP4 renders stored locally on disk — preview or download anytime.
            </p>
          </div>
          {doneExports.length > 1 && (
            <button className="btn btn-secondary" onClick={handleBatchZip} disabled={zipping}>
              {zipping ? <Loader2 size={14} className="spin" /> : <FolderArchive size={14} />}
              Download Batch ZIP
            </button>
          )}
        </div>

        {exportsList.length === 0 ? (
          <div className="empty-state">
            <Film size={24} />
            <span>No rendered clips yet. Open a project in Studio and click Render MP4.</span>
          </div>
        ) : (
          <div className="exports-table">
            {exportsList.map((rec) => (
              <div key={rec.id} className="export-row">
                <div style={{ minWidth: 0 }}>
                  <div className="export-row-title">{rec.clipTitle}</div>
                  <div className="export-row-sub">
                    {rec.projectTitle} · {rec.captionStyle.replace('_', ' ')}
                  </div>
                </div>
                <div className="mono" style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
                  {rec.aspectRatio} · {rec.quality}
                </div>
                <div className="mono" style={{ fontSize: 12, color: 'var(--text-secondary)' }}>
                  {rec.duration ? formatTime(rec.duration, true) : '—'}
                </div>
                <div className="mono" style={{ fontSize: 12 }}>
                  {rec.status === 'done' ? (
                    <span style={{ color: 'var(--score-high)' }}>{formatBytes(rec.sizeBytes)}</span>
                  ) : rec.status === 'error' ? (
                    <span style={{ color: 'var(--danger)' }}>Failed</span>
                  ) : (
                    <span style={{ color: 'var(--accent)', display: 'inline-flex', alignItems: 'center', gap: 6 }}>
                      <Loader2 size={12} className="spin" /> Rendering
                    </span>
                  )}
                </div>
                <div style={{ display: 'flex', justifyContent: 'flex-end', gap: 6 }}>
                  {rec.status === 'done' && rec.downloadUrl && (
                    <>
                      <button className="btn btn-secondary" onClick={() => setPreview(rec)}>
                        <Play size={13} /> Preview
                      </button>
                      <a
                        className="btn btn-primary"
                        href={`/api/exports/${rec.id}/download`}
                        download={rec.fileName || 'clip.mp4'}
                      >
                        <Download size={13} /> Save
                      </a>
                    </>
                  )}
                </div>
              </div>
            ))}
          </div>
        )}
      </div>

      {preview && preview.downloadUrl && (
        <div className="modal-backdrop" onClick={() => setPreview(null)}>
          <div className="modal-card" style={{ width: 'min(480px, 100%)' }} onClick={(e) => e.stopPropagation()}>
            <div className="modal-head">
              <h2>{preview.clipTitle}</h2>
              <button className="btn-icon" onClick={() => setPreview(null)}>
                <X size={16} />
              </button>
            </div>
            <div className="modal-body" style={{ alignItems: 'center' }}>
              <video
                src={preview.downloadUrl}
                controls
                autoPlay
                style={{
                  maxHeight: '62vh',
                  maxWidth: '100%',
                  borderRadius: 10,
                  background: '#000',
                }}
              />
              <div className="hint-text mono">
                {preview.width}×{preview.height} · {formatBytes(preview.sizeBytes)} · No watermark
              </div>
            </div>
            <div className="modal-foot">
              <button className="btn btn-secondary" onClick={() => setPreview(null)}>
                Close
              </button>
              <a
                className="btn btn-accent"
                href={`/api/exports/${preview.id}/download`}
                download={preview.fileName || 'clip.mp4'}
              >
                <Download size={14} /> Download MP4
              </a>
            </div>
          </div>
        </div>
      )}
    </main>
  );
};
