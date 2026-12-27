import React, { useRef, useState } from 'react';
import {
  Film,
  Link2,
  Loader2,
  Play,
  Scissors,
  ShieldCheck,
  Sparkles,
  Trash2,
  Upload,
} from 'lucide-react';
import { api, formatTime } from '../api';
import type { ProjectSummary } from '../types';

interface LibraryViewProps {
  projects: ProjectSummary[];
  loading: boolean;
  onOpenProject: (id: string) => void;
  onRefresh: () => void;
  onToast: (msg: string, type?: 'ok' | 'error') => void;
}

export const LibraryView: React.FC<LibraryViewProps> = ({
  projects,
  loading,
  onOpenProject,
  onRefresh,
  onToast,
}) => {
  const fileInputRef = useRef<HTMLInputElement>(null);
  const [dragging, setDragging] = useState(false);
  const [urlInput, setUrlInput] = useState('');
  const [promptInput, setPromptInput] = useState('');
  const [busy, setBusy] = useState<'upload' | 'url' | 'demo' | null>(null);

  const handleFiles = async (file: File | undefined) => {
    if (!file) return;
    setBusy('upload');
    try {
      const proj = await api.uploadVideo(file, undefined, promptInput.trim() || undefined);
      onToast(`Processed "${proj.title}" — ${proj.clips.length} clips ready`);
      onRefresh();
      onOpenProject(proj.id);
    } catch (e: unknown) {
      onToast(e instanceof Error ? e.message : 'Upload failed', 'error');
    } finally {
      setBusy(null);
    }
  };

  const handleImportUrl = async (e: React.FormEvent) => {
    e.preventDefault();
    if (!urlInput.trim()) return;
    setBusy('url');
    try {
      const proj = await api.importUrl(urlInput.trim(), undefined, promptInput.trim() || undefined);
      onToast(`Imported "${proj.title}" — ${proj.clips.length} clips found`);
      setUrlInput('');
      onRefresh();
      onOpenProject(proj.id);
    } catch (err: unknown) {
      onToast(err instanceof Error ? err.message : 'URL import failed', 'error');
    } finally {
      setBusy(null);
    }
  };

  const handleDelete = async (e: React.MouseEvent, p: ProjectSummary) => {
    e.stopPropagation();
    try {
      await api.deleteProject(p.id);
      onToast(`Removed "${p.title}"`);
      onRefresh();
    } catch (err: unknown) {
      onToast(err instanceof Error ? err.message : 'Delete failed', 'error');
    }
  };

  const handleLoadDemo = async () => {
    setBusy('demo');
    try {
      const demo = await api.restoreDemo();
      onRefresh();
      onOpenProject(demo.id);
    } catch (err: unknown) {
      onToast(err instanceof Error ? err.message : 'Could not load demo', 'error');
    } finally {
      setBusy(null);
    }
  };

  return (
    <main className="library-page">
      <div className="library-inner">
        <div className="library-header">
          <div>
            <h1 className="library-title">Cut smarter. Export clean.</h1>
            <p className="library-sub">
              Drop in a podcast, interview, or video link to pull high-retention vertical shorts with
              live word-by-word captions and zero watermarks or credit caps.
            </p>
          </div>
          <button className="btn btn-secondary" onClick={handleLoadDemo} disabled={busy !== null}>
            {busy === 'demo' ? <Loader2 size={14} className="spin" /> : <Play size={14} />}
            Open Demo Episode
          </button>
        </div>

        <div className="import-panel">
          <div
            id="upload-dropzone"
            className={`dropzone${dragging ? ' dragging' : ''}`}
            onClick={() => fileInputRef.current?.click()}
            onDragOver={(e) => {
              e.preventDefault();
              setDragging(true);
            }}
            onDragLeave={() => setDragging(false)}
            onDrop={(e) => {
              e.preventDefault();
              setDragging(false);
              handleFiles(e.dataTransfer.files?.[0]);
            }}
          >
            <input
              ref={fileInputRef}
              type="file"
              accept="video/*"
              hidden
              onChange={(e) => handleFiles(e.target.files?.[0])}
            />
            <div className="dropzone-icon">
              {busy === 'upload' ? <Loader2 size={20} className="spin" /> : <Upload size={20} />}
            </div>
            <div className="dropzone-title">
              {busy === 'upload' ? 'Extracting waveform & highlights...' : 'Drop a video file to start clipping'}
            </div>
            <div className="dropzone-meta">
              MP4, MOV, WebM, MKV · Processed locally with ffmpeg · Never expires
            </div>
          </div>

          <form className="url-panel" onSubmit={handleImportUrl}>
            <div>
              <label className="field-label" htmlFor="import-url-input">
                <span>Import from URL</span>
                <span style={{ color: 'var(--text-secondary)', fontWeight: 500, textTransform: 'none', letterSpacing: 0 }}>
                  YouTube · Direct MP4 · Vimeo
                </span>
              </label>
              <div className="url-row">
                <input
                  id="import-url-input"
                  className="input"
                  type="url"
                  placeholder="https://youtube.com/watch?v=..."
                  value={urlInput}
                  onChange={(e) => setUrlInput(e.target.value)}
                  disabled={busy !== null}
                />
                <button
                  id="import-url-btn"
                  type="submit"
                  className="btn btn-primary"
                  disabled={!urlInput.trim() || busy !== null}
                >
                  {busy === 'url' ? <Loader2 size={14} className="spin" /> : <Link2 size={14} />}
                  Import
                </button>
              </div>
            </div>

            <div>
              <label className="field-label" htmlFor="import-prompt-input">
                <span>Optional Moment Focus</span>
              </label>
              <input
                id="import-prompt-input"
                className="input"
                type="text"
                placeholder='e.g. "pricing mistakes, bold opinions, or growth lessons"'
                value={promptInput}
                onChange={(e) => setPromptInput(e.target.value)}
                disabled={busy !== null}
              />
            </div>

            <div className="hint-text">
              Runs locally out of the box using audio energy peaks. Add an OpenAI, Gemini, or Deepgram key in Settings for AI transcription &amp; LLM hook scoring.
            </div>
          </form>
        </div>

        <div className="section-head">
          <h2>Your Projects ({projects.length})</h2>
        </div>

        {loading && projects.length === 0 ? (
          <div className="empty-state">
            <Loader2 size={22} className="spin" />
            <span>Loading studio library...</span>
          </div>
        ) : projects.length === 0 ? (
          <div className="empty-state">
            <Film size={24} />
            <span>No projects yet. Upload a video or open the sample podcast episode.</span>
            <button className="btn btn-accent" onClick={handleLoadDemo}>
              Load Demo Episode
            </button>
          </div>
        ) : (
          <div className="projects-grid">
            {projects.map((p) => (
              <div
                key={p.id}
                id={`project-card-${p.id}`}
                className="project-card"
                onClick={() => onOpenProject(p.id)}
              >
                <div className="project-thumb">
                  {p.thumbUrl && <img src={p.thumbUrl} alt={p.title} />}
                  <span className="thumb-source">{p.sourceType}</span>
                  <span className="thumb-duration">{formatTime(p.duration)}</span>
                </div>
                <div className="project-body">
                  <div className="project-name">{p.title}</div>
                  <div className="project-stats">
                    <span>
                      {p.clipCount} clips · {p.width}×{p.height}
                    </span>
                    <div style={{ display: 'flex', alignItems: 'center', gap: 6 }}>
                      {p.topScore > 0 && (
                        <span className={`score-pill${p.topScore < 90 ? ' mid' : ''}`}>
                          {p.topScore}
                        </span>
                      )}
                      {p.sourceType !== 'demo' && (
                        <button
                          className="btn-icon"
                          style={{ width: 24, height: 24 }}
                          title="Delete project"
                          onClick={(e) => handleDelete(e, p)}
                        >
                          <Trash2 size={13} />
                        </button>
                      )}
                    </div>
                  </div>
                </div>
              </div>
            ))}
          </div>
        )}

        <div className="feature-strip">
          <span>
            <ShieldCheck size={14} /> Zero watermarks &amp; no expiring clips
          </span>
          <span>
            <Scissors size={14} /> Real ffmpeg 1080p MP4 &amp; animated ASS subtitles
          </span>
          <span>
            <Sparkles size={14} /> Premiere / DaVinci FCPXML &amp; SRT/VTT handoff
          </span>
        </div>
      </div>
    </main>
  );
};
