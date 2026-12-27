import React, { useCallback, useEffect, useMemo, useRef, useState } from 'react';
import {
  BarChart3,
  Check,
  Copy,
  Download,
  FileCode2,
  FileText,
  Frame,
  Loader2,
  Pause,
  Play,
  Plus,
  Repeat,
  RotateCcw,
  RotateCw,
  Scissors,
  Search,
  Star,
  Subtitles,
  Trash2,
  Volume2,
  VolumeX,
} from 'lucide-react';
import { api, formatBytes, formatTime } from '../api';
import { CAPTION_STYLES } from '../types';
import type {
  AspectRatio,
  CaptionPosition,
  ClipItem,
  ExportRecord,
  LayoutMode,
  ProjectDetail,
} from '../types';
import { VideoStage } from './VideoStage';
import { WaveformTimeline } from './WaveformTimeline';

interface StudioViewProps {
  project: ProjectDetail;
  exportsList: ExportRecord[];
  onProjectUpdate: (p: ProjectDetail) => void;
  onExportCreated: (rec: ExportRecord) => void;
  onToast: (msg: string, type?: 'ok' | 'error') => void;
}

const SWATCHES = ['', '#F5B041', '#4ADE80', '#FF6B4A', '#60A5FA', '#F4F2EC'];

type InspectorTab = 'captions' | 'frame' | 'score' | 'export';

export const StudioView: React.FC<StudioViewProps> = ({
  project,
  exportsList,
  onProjectUpdate,
  onExportCreated,
  onToast,
}) => {
  const videoRef = useRef<HTMLVideoElement | null>(null);
  const [selectedClipId, setSelectedClipId] = useState<string>(project.clips[0]?.id || '');
  const [sortBy, setSortBy] = useState<'score' | 'time'>('score');
  const [tab, setTab] = useState<InspectorTab>('captions');

  const [currentTime, setCurrentTime] = useState<number>(project.clips[0]?.start || 0);
  const [isPlaying, setIsPlaying] = useState(false);
  const [muted, setMuted] = useState(false);
  const [loopClip, setLoopClip] = useState(true);

  const [promptQuery, setPromptQuery] = useState('');
  const [findingClips, setFindingClips] = useState(false);

  const [editingTranscript, setEditingTranscript] = useState(false);
  const [transcriptDraft, setTranscriptDraft] = useState(project.transcriptText || '');

  const [exportQuality, setExportQuality] = useState<'1080p' | '720p'>('1080p');
  const [burnCaptions, setBurnCaptions] = useState(true);
  const [exporting, setExporting] = useState(false);

  // Sync selection when switching projects
  useEffect(() => {
    const first = project.clips[0];
    setSelectedClipId(first?.id || '');
    setCurrentTime(first?.start || 0);
    setTranscriptDraft(project.transcriptText || '');
    setIsPlaying(false);
  }, [project.id]);

  const sortedClips = useMemo(() => {
    const list = [...(project.clips || [])];
    if (sortBy === 'score') {
      list.sort((a, b) => (b.starred ? 1 : 0) - (a.starred ? 1 : 0) || b.score - a.score);
    } else {
      list.sort((a, b) => a.start - b.start);
    }
    return list;
  }, [project.clips, sortBy]);

  const activeClip = useMemo(() => {
    return project.clips.find((c) => c.id === selectedClipId) || sortedClips[0] || null;
  }, [project.clips, selectedClipId, sortedClips]);

  const otherClips = useMemo(() => {
    if (!activeClip) return [];
    return project.clips.filter((c) => c.id !== activeClip.id);
  }, [project.clips, activeClip]);

  const clipExports = useMemo(() => {
    if (!activeClip) return [];
    return exportsList.filter((e) => e.projectId === project.id && e.clipId === activeClip.id);
  }, [exportsList, project.id, activeClip]);

  const seekTo = useCallback(
    (t: number) => {
      const clamped = Math.max(0, Math.min(project.duration, t));
      setCurrentTime(clamped);
      if (videoRef.current) {
        videoRef.current.currentTime = clamped;
      }
    },
    [project.duration]
  );

  const selectClip = (clip: ClipItem) => {
    setSelectedClipId(clip.id);
    seekTo(clip.start);
  };

  const togglePlay = useCallback(() => {
    const v = videoRef.current;
    if (!v || !activeClip) return;
    if (v.paused) {
      if (v.currentTime < activeClip.start || v.currentTime >= activeClip.end - 0.1) {
        v.currentTime = activeClip.start;
      }
      v.play()
        .then(() => setIsPlaying(true))
        .catch(() => setIsPlaying(false));
    } else {
      v.pause();
      setIsPlaying(false);
    }
  }, [activeClip]);

  const patchClipLocal = (clipId: string, patch: Partial<ClipItem>) => {
    onProjectUpdate({
      ...project,
      clips: project.clips.map((c) => (c.id === clipId ? { ...c, ...patch } : c)),
    });
  };

  const saveClipPatch = useCallback(
    async (clipId: string, patch: Partial<ClipItem>) => {
      patchClipLocal(clipId, patch);
      try {
        const updated = await api.updateClip(project.id, clipId, patch);
        onProjectUpdate({
          ...project,
          clips: project.clips.map((c) => (c.id === clipId ? updated : c)),
        });
      } catch (e: unknown) {
        onToast(e instanceof Error ? e.message : 'Could not save clip edit', 'error');
      }
    },
    [project, onProjectUpdate, onToast]
  );

  // Keyboard shortcuts for snappy pro editing
  useEffect(() => {
    const onKey = (e: KeyboardEvent) => {
      const tag = (e.target as HTMLElement)?.tagName;
      if (tag === 'INPUT' || tag === 'TEXTAREA' || tag === 'SELECT') return;
      if (e.code === 'Space') {
        e.preventDefault();
        togglePlay();
      } else if (e.key === 'j' || e.key === 'J') {
        seekTo(currentTime - 5);
      } else if (e.key === 'l' || e.key === 'L') {
        seekTo(currentTime + 5);
      } else if (e.key === '[' && activeClip) {
        const st = Math.max(0, Math.min(activeClip.end - 1, currentTime));
        saveClipPatch(activeClip.id, { start: Number(st.toFixed(2)) });
        onToast(`In point set to ${formatTime(st, true)}`);
      } else if (e.key === ']' && activeClip) {
        const en = Math.min(project.duration, Math.max(activeClip.start + 1, currentTime));
        saveClipPatch(activeClip.id, { end: Number(en.toFixed(2)) });
        onToast(`Out point set to ${formatTime(en, true)}`);
      }
    };
    window.addEventListener('keydown', onKey);
    return () => window.removeEventListener('keydown', onKey);
  }, [togglePlay, seekTo, currentTime, activeClip, project.duration, saveClipPatch, onToast]);

  const handleFindMoments = async (e: React.FormEvent) => {
    e.preventDefault();
    setFindingClips(true);
    try {
      const res = await api.findClips(project.id, promptQuery.trim() || undefined, false);
      onProjectUpdate({ ...project, clips: res.clips });
      if (res.clips[0]) {
        setSelectedClipId(res.clips[0].id);
        seekTo(res.clips[0].start);
      }
      onToast(`Added ${res.added} new highlight clip${res.added === 1 ? '' : 's'}`);
      setPromptQuery('');
    } catch (err: unknown) {
      onToast(err instanceof Error ? err.message : 'Highlight search failed', 'error');
    } finally {
      setFindingClips(false);
    }
  };

  const handleNewCustomClip = async () => {
    const start = Math.max(0, Math.min(project.duration - 10, currentTime));
    const end = Math.min(project.duration, start + 15);
    try {
      const created = await api.createClip(project.id, {
        title: `Custom Cut (${formatTime(start)}–${formatTime(end)})`,
        start,
        end,
      });
      onProjectUpdate({ ...project, clips: [created, ...project.clips] });
      setSelectedClipId(created.id);
      seekTo(created.start);
      onToast('Created new clip at playhead');
    } catch (err: unknown) {
      onToast(err instanceof Error ? err.message : 'Could not create clip', 'error');
    }
  };

  const handleDeleteClip = async (clipId: string) => {
    try {
      await api.deleteClip(project.id, clipId);
      const next = project.clips.filter((c) => c.id !== clipId);
      onProjectUpdate({ ...project, clips: next });
      if (selectedClipId === clipId) {
        setSelectedClipId(next[0]?.id || '');
      }
      onToast('Clip deleted');
    } catch (err: unknown) {
      onToast(err instanceof Error ? err.message : 'Delete failed', 'error');
    }
  };

  const handleSaveTranscript = async () => {
    try {
      const updated = await api.updateTranscript(project.id, transcriptDraft);
      onProjectUpdate(updated);
      setEditingTranscript(false);
      onToast('Transcript updated and re-synced to timeline');
    } catch (err: unknown) {
      onToast(err instanceof Error ? err.message : 'Transcript save failed', 'error');
    }
  };

  const handleExport = async () => {
    if (!activeClip) return;
    setExporting(true);
    try {
      const rec = await api.exportClip(project.id, activeClip.id, {
        aspectRatio: activeClip.aspectRatio,
        quality: exportQuality,
        layout: activeClip.layout,
        focusX: activeClip.focusX,
        burnCaptions,
        captionStyle: activeClip.captionStyle,
        highlightColor: activeClip.highlightColor || undefined,
        captionPosition: activeClip.captionPosition,
        fontSizeMult: activeClip.fontSizeMult,
        burnHookTitle: activeClip.burnHookTitle,
        hookTitle: activeClip.hook,
      });
      onExportCreated(rec);
      setTab('export');
      onToast(`Rendering "${activeClip.title}" (${exportQuality} MP4)...`);
    } catch (err: unknown) {
      onToast(err instanceof Error ? err.message : 'Export failed', 'error');
    } finally {
      setExporting(false);
    }
  };

  const handleCopyTags = () => {
    if (!activeClip) return;
    const text = `${activeClip.title}\n\n${activeClip.hashtags.join(' ')}`;
    navigator.clipboard.writeText(text).catch(() => {});
    onToast('Title & hashtags copied');
  };

  if (!activeClip) {
    return (
      <main className="studio-center" style={{ padding: 48, justifyContent: 'center', alignItems: 'center' }}>
        <div className="empty-state" style={{ maxWidth: 420 }}>
          <Scissors size={26} />
          <span>No clips yet for this video.</span>
          <button className="btn btn-accent" onClick={handleNewCustomClip}>
            <Plus size={14} /> Create First Clip
          </button>
        </div>
      </main>
    );
  }

  return (
    <div className="studio-layout">
      {/* Left Rail: Clip Selector & AI Prompt Search */}
      <aside className="clips-rail">
        <div className="rail-head">
          <div className="rail-title-row">
            <h2>Clips ({project.clips.length})</h2>
            <div style={{ display: 'flex', alignItems: 'center', gap: 4 }}>
              <button
                className="btn-ghost"
                style={{ fontSize: 11, height: 26, padding: '0 7px', borderRadius: 5 }}
                onClick={() => setSortBy(sortBy === 'score' ? 'time' : 'score')}
                title="Toggle sort order"
              >
                {sortBy === 'score' ? 'By Score' : 'By Time'}
              </button>
              <button
                className="btn-icon"
                style={{ width: 26, height: 26 }}
                onClick={handleNewCustomClip}
                title="Create clip at playhead"
              >
                <Plus size={14} />
              </button>
            </div>
          </div>

          <form className="prompt-search" onSubmit={handleFindMoments}>
            <Search size={13} style={{ color: 'var(--text-muted)', flexShrink: 0 }} />
            <input
              id="find-moment-input"
              placeholder="Find moment by prompt..."
              value={promptQuery}
              onChange={(e) => setPromptQuery(e.target.value)}
            />
            <button
              id="find-moment-btn"
              type="submit"
              className="btn-ghost"
              style={{ height: 24, padding: '0 7px', fontSize: 11, color: 'var(--accent)' }}
              disabled={findingClips}
            >
              {findingClips ? <Loader2 size={12} className="spin" /> : 'Find'}
            </button>
          </form>
        </div>

        <div className="clips-list">
          {sortedClips.map((c) => {
            const isSel = c.id === activeClip.id;
            const dur = Math.max(0.5, c.end - c.start);
            return (
              <div
                key={c.id}
                id={`clip-card-${c.id}`}
                className={`clip-card${isSel ? ' selected' : ''}`}
                onClick={() => selectClip(c)}
              >
                <div className="clip-thumb-mini">
                  {c.thumbUrl && <img src={c.thumbUrl} alt={c.title} />}
                </div>
                <div className="clip-meta">
                  <div className="clip-card-top">
                    <span className={`clip-score${c.score < 90 ? ' mid' : ''}`}>{c.score}</span>
                    <button
                      className="btn-icon"
                      style={{ width: 20, height: 20 }}
                      onClick={(e) => {
                        e.stopPropagation();
                        saveClipPatch(c.id, { starred: !c.starred });
                      }}
                      title="Star clip"
                    >
                      <Star
                        size={12}
                        fill={c.starred ? 'var(--accent)' : 'none'}
                        color={c.starred ? 'var(--accent)' : 'var(--text-muted)'}
                      />
                    </button>
                  </div>
                  <div className="clip-card-title">{c.title}</div>
                  <div className="clip-card-bottom mono">
                    <span>{formatTime(c.start)}</span>
                    <span>{dur.toFixed(1)}s</span>
                  </div>
                </div>
              </div>
            );
          })}
        </div>
      </aside>

      {/* Center Stage: Live Video Preview + Transport + Waveform Timeline */}
      <section className="studio-center">
        <VideoStage
          videoUrl={project.videoUrl}
          videoRef={videoRef}
          clip={activeClip}
          currentTime={currentTime}
          isPlaying={isPlaying}
          muted={muted}
          loopClip={loopClip}
          onTimeUpdate={setCurrentTime}
          onTogglePlay={togglePlay}
        />

        <div className="transport-bar">
          <div className="transport-group">
            <button
              className="btn-icon"
              onClick={() => seekTo(Math.max(activeClip.start, currentTime - 5))}
              title="Back 5s (J)"
            >
              <RotateCcw size={15} />
            </button>
            <button id="play-pause-btn" className="play-btn" onClick={togglePlay} title="Play / Pause (Space)">
              {isPlaying ? <Pause size={15} /> : <Play size={15} style={{ marginLeft: 2 }} />}
            </button>
            <button
              className="btn-icon"
              onClick={() => seekTo(Math.min(activeClip.end, currentTime + 5))}
              title="Forward 5s (L)"
            >
              <RotateCw size={15} />
            </button>
            <button
              className="btn-icon"
              onClick={() => setMuted((m) => !m)}
              title={muted ? 'Unmute' : 'Mute'}
            >
              {muted ? <VolumeX size={15} /> : <Volume2 size={15} />}
            </button>
            <button
              className="btn-icon"
              onClick={() => setLoopClip((l) => !l)}
              style={{ color: loopClip ? 'var(--accent)' : undefined }}
              title="Loop selected clip"
            >
              <Repeat size={14} />
            </button>
            <span className="time-readout">
              <strong>{formatTime(currentTime, true)}</strong> / {formatTime(project.duration, true)}
            </span>
          </div>

          <div className="transport-group">
            <div className="ar-pills">
              {(['9:16', '4:5', '1:1', '16:9'] as AspectRatio[]).map((ar) => (
                <button
                  key={ar}
                  className={`ar-pill${activeClip.aspectRatio === ar ? ' active' : ''}`}
                  onClick={() => saveClipPatch(activeClip.id, { aspectRatio: ar })}
                >
                  {ar}
                </button>
              ))}
            </div>

            <button
              id="quick-export-btn"
              className="btn btn-accent"
              onClick={handleExport}
              disabled={exporting}
            >
              {exporting ? <Loader2 size={14} className="spin" /> : <Download size={14} />}
              Render MP4
            </button>
          </div>
        </div>

        <WaveformTimeline
          waveform={project.waveform || []}
          duration={project.duration}
          currentTime={currentTime}
          clipStart={activeClip.start}
          clipEnd={activeClip.end}
          otherClips={otherClips}
          onSeek={seekTo}
          onTrimChange={(st, en, commit) => {
            if (commit) {
              saveClipPatch(activeClip.id, { start: st, end: en });
            } else {
              patchClipLocal(activeClip.id, { start: st, end: en });
            }
          }}
        />
      </section>

      {/* Right Inspector */}
      <aside className="inspector">
        <div className="inspector-tabs">
          <button
            id="tab-captions"
            className={`inspector-tab${tab === 'captions' ? ' active' : ''}`}
            onClick={() => setTab('captions')}
          >
            <Subtitles size={13} /> Text
          </button>
          <button
            id="tab-frame"
            className={`inspector-tab${tab === 'frame' ? ' active' : ''}`}
            onClick={() => setTab('frame')}
          >
            <Frame size={13} /> Frame
          </button>
          <button
            id="tab-score"
            className={`inspector-tab${tab === 'score' ? ' active' : ''}`}
            onClick={() => setTab('score')}
          >
            <BarChart3 size={13} /> Score
          </button>
          <button
            id="tab-export"
            className={`inspector-tab${tab === 'export' ? ' active' : ''}`}
            onClick={() => setTab('export')}
          >
            <Download size={13} /> Export
          </button>
        </div>

        <div className="inspector-body">
          {tab === 'captions' && (
            <>
              <div>
                <div className="field-label">Caption Style</div>
                <div className="style-grid">
                  {Object.entries(CAPTION_STYLES).map(([id, preset]) => (
                    <button
                      key={id}
                      id={`style-${id}`}
                      className={`style-card${activeClip.captionStyle === id ? ' active' : ''}`}
                      onClick={() => saveClipPatch(activeClip.id, { captionStyle: id })}
                    >
                      <span
                        className="style-sample"
                        style={{
                          fontFamily: preset.font,
                          color: preset.highlight,
                          textTransform: preset.uppercase ? 'uppercase' : 'none',
                        }}
                      >
                        Abc 123
                      </span>
                      <span className="style-name">{preset.label}</span>
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <div className="field-label">Highlight Accent</div>
                <div className="swatch-row">
                  {SWATCHES.map((hex) => {
                    const active = (activeClip.highlightColor || '') === hex;
                    return (
                      <button
                        key={hex || 'default'}
                        className={`swatch${active ? ' active' : ''}`}
                        title={hex || 'Preset default'}
                        style={{
                          background:
                            hex || CAPTION_STYLES[activeClip.captionStyle]?.highlight || '#F5B041',
                          opacity: hex ? 1 : 0.85,
                        }}
                        onClick={() => saveClipPatch(activeClip.id, { highlightColor: hex })}
                      />
                    );
                  })}
                </div>
              </div>

              <div>
                <div className="field-label">Position</div>
                <div className="seg-control">
                  {(['top', 'center', 'bottom'] as CaptionPosition[]).map((pos) => (
                    <button
                      key={pos}
                      className={`seg-btn${activeClip.captionPosition === pos ? ' active' : ''}`}
                      onClick={() => saveClipPatch(activeClip.id, { captionPosition: pos })}
                    >
                      {pos.charAt(0).toUpperCase() + pos.slice(1)}
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <div className="field-label">
                  <span>Caption Size</span>
                  <span className="mono">{Math.round((activeClip.fontSizeMult || 1) * 100)}%</span>
                </div>
                <input
                  type="range"
                  className="range-input"
                  min={0.75}
                  max={1.35}
                  step={0.05}
                  value={activeClip.fontSizeMult || 1}
                  onChange={(e) => patchClipLocal(activeClip.id, { fontSizeMult: Number(e.target.value) })}
                  onMouseUp={(e) =>
                    saveClipPatch(activeClip.id, {
                      fontSizeMult: Number((e.target as HTMLInputElement).value),
                    })
                  }
                />
              </div>

              <div>
                <div className="toggle-row" onClick={() => saveClipPatch(activeClip.id, { burnHookTitle: !activeClip.burnHookTitle })} style={{ cursor: 'pointer' }}>
                  <span>Opening Hook Banner (3.6s)</span>
                  <button className={`switch${activeClip.burnHookTitle ? ' on' : ''}`} aria-label="Toggle hook banner" />
                </div>
                {activeClip.burnHookTitle && (
                  <input
                    className="input"
                    style={{ marginTop: 8 }}
                    placeholder="Hook title..."
                    value={activeClip.hook}
                    onChange={(e) => patchClipLocal(activeClip.id, { hook: e.target.value })}
                    onBlur={(e) => saveClipPatch(activeClip.id, { hook: e.target.value })}
                  />
                )}
              </div>

              <div className="divider" />

              <div>
                <div className="field-label">
                  <span>Clip Transcript</span>
                  <button
                    style={{ color: 'var(--accent)', fontSize: 11, textTransform: 'none', letterSpacing: 0 }}
                    onClick={() => setEditingTranscript((v) => !v)}
                  >
                    {editingTranscript ? 'Cancel' : 'Edit Full Script'}
                  </button>
                </div>

                {editingTranscript ? (
                  <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                    <textarea
                      className="textarea"
                      rows={7}
                      value={transcriptDraft}
                      onChange={(e) => setTranscriptDraft(e.target.value)}
                      placeholder="Paste or edit the full video transcript..."
                    />
                    <button className="btn btn-primary" onClick={handleSaveTranscript}>
                      <Check size={13} /> Sync Transcript
                    </button>
                  </div>
                ) : activeClip.words.length > 0 ? (
                  <div className="transcript-box">
                    {activeClip.words.map((w, i) => {
                      const isActive = currentTime >= w.start && currentTime <= w.end;
                      return (
                        <span
                          key={`${w.start}-${i}`}
                          className={`tw-word${isActive ? ' active' : ''}`}
                          onClick={() => seekTo(w.start)}
                        >
                          {w.word}
                        </span>
                      );
                    })}
                  </div>
                ) : (
                  <div className="hint-text">
                    No transcript yet for this video. Click &ldquo;Edit Full Script&rdquo; to paste one, or add an OpenAI / Deepgram key in Settings for automatic word timestamps.
                  </div>
                )}
              </div>
            </>
          )}

          {tab === 'frame' && (
            <>
              <div>
                <div className="field-label">Aspect Ratio</div>
                <div className="style-grid">
                  {(
                    [
                      ['9:16', 'Reels / Shorts / TikTok'],
                      ['4:5', 'Instagram / LinkedIn Feed'],
                      ['1:1', 'Square Social Post'],
                      ['16:9', 'YouTube / Wide'],
                    ] as [AspectRatio, string][]
                  ).map(([ar, desc]) => (
                    <button
                      key={ar}
                      className={`style-card${activeClip.aspectRatio === ar ? ' active' : ''}`}
                      onClick={() => saveClipPatch(activeClip.id, { aspectRatio: ar })}
                    >
                      <span className="style-sample mono">{ar}</span>
                      <span className="style-name">{desc}</span>
                    </button>
                  ))}
                </div>
              </div>

              <div>
                <div className="field-label">Reframe Layout</div>
                <div className="seg-control">
                  {(
                    [
                      ['crop', 'Smart Crop'],
                      ['fit_blur', 'Fit + Blur'],
                      ['split_focus', 'Split 2-Cam'],
                    ] as [LayoutMode, string][]
                  ).map(([mode, label]) => (
                    <button
                      key={mode}
                      id={`layout-${mode}`}
                      className={`seg-btn${activeClip.layout === mode ? ' active' : ''}`}
                      onClick={() => saveClipPatch(activeClip.id, { layout: mode })}
                    >
                      {label}
                    </button>
                  ))}
                </div>
              </div>

              {activeClip.layout === 'crop' && (
                <div>
                  <div className="field-label">
                    <span>Speaker Focal Point</span>
                    <span className="mono">{Math.round(activeClip.focusX ?? 50)}%</span>
                  </div>
                  <input
                    type="range"
                    className="range-input"
                    min={0}
                    max={100}
                    step={1}
                    value={activeClip.focusX ?? 50}
                    onChange={(e) => patchClipLocal(activeClip.id, { focusX: Number(e.target.value) })}
                    onMouseUp={(e) =>
                      saveClipPatch(activeClip.id, { focusX: Number((e.target as HTMLInputElement).value) })
                    }
                  />
                  <div className="hint-text" style={{ marginTop: 6 }}>
                    Slide left or right to keep the active speaker dead-center in vertical exports.
                  </div>
                </div>
              )}

              <div className="divider" />

              <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                <div className="field-label">Clip Title</div>
                <input
                  className="input"
                  value={activeClip.title}
                  onChange={(e) => patchClipLocal(activeClip.id, { title: e.target.value })}
                  onBlur={(e) => saveClipPatch(activeClip.id, { title: e.target.value })}
                />
                <button
                  className="btn btn-danger"
                  style={{ marginTop: 6 }}
                  onClick={() => handleDeleteClip(activeClip.id)}
                >
                  <Trash2 size={13} /> Delete Clip
                </button>
              </div>
            </>
          )}

          {tab === 'score' && (
            <>
              <div className="score-hero">
                <div>
                  <div className="field-label" style={{ marginBottom: 4 }}>Virality Score</div>
                  <div className="hint-text">Composite retention estimate</div>
                </div>
                <div className={`score-big${activeClip.score < 90 ? ' mid' : ''}`}>
                  {activeClip.score}
                </div>
              </div>

              <div className="meter-list">
                {(
                  [
                    ['Hook Strength', activeClip.breakdown?.hook ?? 86],
                    ['Flow & Pacing', activeClip.breakdown?.flow ?? 84],
                    ['Value Density', activeClip.breakdown?.value ?? 85],
                    ['Shareability', activeClip.breakdown?.share ?? 82],
                  ] as [string, number][]
                ).map(([label, val]) => (
                  <div className="meter-item" key={label}>
                    <div className="meter-row">
                      <span style={{ color: 'var(--text-secondary)' }}>{label}</span>
                      <span className="mono" style={{ fontWeight: 600 }}>{val}/100</span>
                    </div>
                    <div className="meter-track">
                      <div
                        className={`meter-fill${val >= 90 ? ' high' : ''}`}
                        style={{ width: `${val}%` }}
                      />
                    </div>
                  </div>
                ))}
              </div>

              <div>
                <div className="field-label">Why This Moment Works</div>
                <p style={{ margin: 0, fontSize: 13, color: 'var(--text-secondary)', lineHeight: 1.55 }}>
                  {activeClip.reason}
                </p>
              </div>

              <div>
                <div className="field-label">
                  <span>Suggested Hashtags</span>
                  <button
                    style={{ color: 'var(--accent)', fontSize: 11, textTransform: 'none', letterSpacing: 0, display: 'inline-flex', alignItems: 'center', gap: 4 }}
                    onClick={handleCopyTags}
                  >
                    <Copy size={11} /> Copy
                  </button>
                </div>
                <div className="tag-row">
                  {(activeClip.hashtags || []).map((t) => (
                    <span className="tag-chip" key={t}>{t}</span>
                  ))}
                </div>
              </div>
            </>
          )}

          {tab === 'export' && (
            <>
              <div>
                <div className="field-label">Render Quality</div>
                <div className="seg-control" style={{ gridTemplateColumns: '1fr 1fr' }}>
                  <button
                    className={`seg-btn${exportQuality === '1080p' ? ' active' : ''}`}
                    onClick={() => setExportQuality('1080p')}
                  >
                    1080p HD (Crisp)
                  </button>
                  <button
                    className={`seg-btn${exportQuality === '720p' ? ' active' : ''}`}
                    onClick={() => setExportQuality('720p')}
                  >
                    720p (Fast)
                  </button>
                </div>
              </div>

              <div
                className="toggle-row"
                style={{ cursor: 'pointer' }}
                onClick={() => setBurnCaptions((b) => !b)}
              >
                <span>Burn Animated Captions</span>
                <button className={`switch${burnCaptions ? ' on' : ''}`} aria-label="Toggle burned captions" />
              </div>

              <button
                id="inspector-render-btn"
                className="btn btn-accent"
                style={{ width: '100%', height: 40 }}
                onClick={handleExport}
                disabled={exporting}
              >
                {exporting ? <Loader2 size={15} className="spin" /> : <Download size={15} />}
                Render {activeClip.aspectRatio} MP4 — No Watermark
              </button>

              <div className="divider" />

              <div>
                <div className="field-label">Pro Editor &amp; Subtitle Handoff</div>
                <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                  <a
                    className="btn btn-secondary"
                    style={{ justifyContent: 'flex-start' }}
                    href={api.subtitleUrl(project.id, activeClip.id, 'fcpxml')}
                    download
                  >
                    <FileCode2 size={14} /> Premiere / DaVinci XML (.fcpxml)
                  </a>
                  <a
                    className="btn btn-secondary"
                    style={{ justifyContent: 'flex-start' }}
                    href={api.subtitleUrl(project.id, activeClip.id, 'srt')}
                    download
                  >
                    <FileText size={14} /> Subtitles (.srt)
                  </a>
                  <a
                    className="btn btn-secondary"
                    style={{ justifyContent: 'flex-start' }}
                    href={api.subtitleUrl(project.id, activeClip.id, 'vtt')}
                    download
                  >
                    <FileText size={14} /> Web Captions (.vtt)
                  </a>
                </div>
              </div>

              {clipExports.length > 0 && (
                <>
                  <div className="divider" />
                  <div>
                    <div className="field-label">Recent Renders for This Clip</div>
                    <div style={{ display: 'flex', flexDirection: 'column', gap: 8 }}>
                      {clipExports.slice(0, 4).map((rec) => (
                        <div key={rec.id} className="export-card">
                          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', fontSize: 12 }}>
                            <span className="mono">{rec.aspectRatio} · {rec.quality}</span>
                            {rec.status === 'done' ? (
                              <span style={{ color: 'var(--score-high)' }}>{formatBytes(rec.sizeBytes)}</span>
                            ) : rec.status === 'error' ? (
                              <span style={{ color: 'var(--danger)' }}>Error</span>
                            ) : (
                              <span style={{ color: 'var(--accent)', display: 'inline-flex', alignItems: 'center', gap: 5 }}>
                                <Loader2 size={11} className="spin" /> Rendering
                              </span>
                            )}
                          </div>
                          {rec.status === 'done' && (
                            <a
                              className="btn btn-primary"
                              style={{ height: 30, fontSize: 12 }}
                              href={`/api/exports/${rec.id}/download`}
                              download={rec.fileName || 'clip.mp4'}
                            >
                              <Download size={12} /> Download MP4
                            </a>
                          )}
                          {rec.status === 'error' && (
                            <div className="hint-text" style={{ color: 'var(--danger)' }}>{rec.error}</div>
                          )}
                        </div>
                      ))}
                    </div>
                  </div>
                </>
              )}
            </>
          )}
        </div>
      </aside>
    </div>
  );
};
