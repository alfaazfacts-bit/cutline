import { useCallback, useEffect, useState } from 'react';
import { Film, FolderOpen, Scissors, Settings, SlidersHorizontal } from 'lucide-react';
import { api } from './api';
import { ExportsView } from './components/ExportsView';
import { LibraryView } from './components/LibraryView';
import { SettingsModal } from './components/SettingsModal';
import { StudioView } from './components/StudioView';
import type { ExportRecord, ProjectDetail, ProjectSummary } from './types';

type ViewMode = 'library' | 'studio' | 'exports';

interface ToastItem {
  id: number;
  msg: string;
  type: 'ok' | 'error';
}

export function App() {
  const [view, setView] = useState<ViewMode>('library');
  const [projects, setProjects] = useState<ProjectSummary[]>([]);
  const [activeProject, setActiveProject] = useState<ProjectDetail | null>(null);
  const [exportsList, setExportsList] = useState<ExportRecord[]>([]);
  const [loadingProjects, setLoadingProjects] = useState(true);
  const [settingsOpen, setSettingsOpen] = useState(false);
  const [ffmpegReady, setFfmpegReady] = useState(true);
  const [toasts, setToasts] = useState<ToastItem[]>([]);

  const toast = useCallback((msg: string, type: 'ok' | 'error' = 'ok') => {
    const id = Date.now() + Math.random();
    setToasts((prev) => [...prev, { id, msg, type }]);
    setTimeout(() => {
      setToasts((prev) => prev.filter((t) => t.id !== id));
    }, 3600);
  }, []);

  const refreshProjects = useCallback(async () => {
    setLoadingProjects(true);
    try {
      const res = await api.listProjects();
      setProjects(res.projects);
    } catch {
      toast('Could not reach Cutline backend', 'error');
    } finally {
      setLoadingProjects(false);
    }
  }, [toast]);

  const refreshExports = useCallback(async () => {
    try {
      const res = await api.listExports();
      setExportsList(res.exports);
    } catch {
      // ignore transient poll errors
    }
  }, []);

  useEffect(() => {
    api.health().then((h) => setFfmpegReady(h.ffmpeg)).catch(() => setFfmpegReady(false));
    refreshProjects();
    refreshExports();
  }, [refreshProjects, refreshExports]);

  // Poll exports while any job is rendering
  useEffect(() => {
    const active = exportsList.some((e) => e.status === 'queued' || e.status === 'rendering');
    if (!active) return;
    const timer = setInterval(refreshExports, 1500);
    return () => clearInterval(timer);
  }, [exportsList, refreshExports]);

  const openProject = async (id: string) => {
    try {
      const detail = await api.getProject(id);
      setActiveProject(detail);
      setView('studio');
    } catch (e: unknown) {
      toast(e instanceof Error ? e.message : 'Failed to open project', 'error');
    }
  };

  const handleExportCreated = (rec: ExportRecord) => {
    setExportsList((prev) => [rec, ...prev]);
  };

  const doneCount = exportsList.filter((e) => e.status === 'done').length;

  return (
    <div className="app-shell">
      <header className="topbar">
        <div className="topbar-left">
          <button className="brand" onClick={() => setView('library')}>
            <span className="brand-mark">
              <Scissors size={14} strokeWidth={2.4} />
            </span>
            <span>Cutline</span>
          </button>

          <nav className="nav-tabs" aria-label="Primary navigation">
            <button
              id="nav-library"
              className={`nav-tab${view === 'library' ? ' active' : ''}`}
              onClick={() => setView('library')}
            >
              <FolderOpen size={14} /> Library
            </button>
            <button
              id="nav-studio"
              className={`nav-tab${view === 'studio' ? ' active' : ''}`}
              onClick={() => {
                if (activeProject) {
                  setView('studio');
                } else if (projects[0]) {
                  openProject(projects[0].id);
                } else {
                  toast('Open or upload a project first');
                }
              }}
            >
              <SlidersHorizontal size={14} /> Studio
            </button>
            <button
              id="nav-exports"
              className={`nav-tab${view === 'exports' ? ' active' : ''}`}
              onClick={() => {
                refreshExports();
                setView('exports');
              }}
            >
              <Film size={14} /> Exports
              {doneCount > 0 && <span className="nav-badge">{doneCount}</span>}
            </button>
          </nav>

          {view === 'studio' && activeProject && (
            <div className="topbar-project-crumb">{activeProject.title}</div>
          )}
        </div>

        <div className="topbar-right">
          <span className="status-chip" title="Local rendering engine status">
            <span
              className="status-dot"
              style={{ background: ffmpegReady ? 'var(--score-high)' : 'var(--danger)' }}
            />
            {ffmpegReady ? 'ffmpeg ready' : 'ffmpeg missing'}
          </span>
          <button
            id="open-settings-btn"
            className="btn btn-secondary"
            style={{ height: 32, padding: '0 10px' }}
            onClick={() => setSettingsOpen(true)}
          >
            <Settings size={14} /> Settings
          </button>
        </div>
      </header>

      {view === 'library' && (
        <LibraryView
          projects={projects}
          loading={loadingProjects}
          onOpenProject={openProject}
          onRefresh={refreshProjects}
          onToast={toast}
        />
      )}

      {view === 'studio' && activeProject && (
        <StudioView
          project={activeProject}
          exportsList={exportsList}
          onProjectUpdate={(p) => {
            setActiveProject(p);
            setProjects((prev) =>
              prev.map((s) =>
                s.id === p.id
                  ? {
                      ...s,
                      clipCount: p.clips.length,
                      topScore: Math.max(...p.clips.map((c) => c.score), 0),
                    }
                  : s
              )
            );
          }}
          onExportCreated={handleExportCreated}
          onToast={toast}
        />
      )}

      {view === 'exports' && <ExportsView exportsList={exportsList} onToast={toast} />}

      <SettingsModal open={settingsOpen} onClose={() => setSettingsOpen(false)} onToast={toast} />

      <div className="toast-container">
        {toasts.map((t) => (
          <div key={t.id} className={`toast${t.type === 'error' ? ' error' : ''}`}>
            <span>{t.msg}</span>
          </div>
        ))}
      </div>
    </div>
  );
}

export default App;
