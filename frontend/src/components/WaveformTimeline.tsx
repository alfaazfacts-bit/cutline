import React, { useRef, useState } from 'react';
import { formatTime } from '../api';
import type { ClipItem } from '../types';

interface WaveformTimelineProps {
  waveform: number[];
  duration: number;
  currentTime: number;
  clipStart: number;
  clipEnd: number;
  otherClips: ClipItem[];
  onSeek: (t: number) => void;
  onTrimChange: (start: number, end: number, commit: boolean) => void;
}

export const WaveformTimeline: React.FC<WaveformTimelineProps> = ({
  waveform,
  duration,
  currentTime,
  clipStart,
  clipEnd,
  otherClips,
  onSeek,
  onTrimChange,
}) => {
  const trackRef = useRef<HTMLDivElement>(null);
  const [dragging, setDragging] = useState<'start' | 'end' | 'scrub' | null>(null);

  const safeDur = Math.max(1, duration || 1);
  const startPct = (clipStart / safeDur) * 100;
  const endPct = (clipEnd / safeDur) * 100;
  const playPct = Math.max(0, Math.min(100, (currentTime / safeDur) * 100));

  const timeFromClientX = (clientX: number): number => {
    const rect = trackRef.current?.getBoundingClientRect();
    if (!rect || rect.width <= 0) return 0;
    const ratio = Math.max(0, Math.min(1, (clientX - rect.left) / rect.width));
    return ratio * safeDur;
  };

  const handlePointerDown = (e: React.PointerEvent<HTMLDivElement>, mode: 'start' | 'end' | 'scrub') => {
    e.stopPropagation();
    e.currentTarget.setPointerCapture(e.pointerId);
    setDragging(mode);
    const t = timeFromClientX(e.clientX);
    if (mode === 'scrub') {
      onSeek(t);
    }
  };

  const handlePointerMove = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!dragging) return;
    const t = timeFromClientX(e.clientX);
    if (dragging === 'scrub') {
      onSeek(t);
    } else if (dragging === 'start') {
      const next = Math.max(0, Math.min(clipEnd - 1.0, t));
      onTrimChange(Number(next.toFixed(2)), clipEnd, false);
    } else if (dragging === 'end') {
      const next = Math.min(safeDur, Math.max(clipStart + 1.0, t));
      onTrimChange(clipStart, Number(next.toFixed(2)), false);
    }
  };

  const handlePointerUp = (e: React.PointerEvent<HTMLDivElement>) => {
    if (!dragging) return;
    const t = timeFromClientX(e.clientX);
    if (dragging === 'start') {
      const next = Math.max(0, Math.min(clipEnd - 1.0, t));
      onTrimChange(Number(next.toFixed(2)), clipEnd, true);
    } else if (dragging === 'end') {
      const next = Math.min(safeDur, Math.max(clipStart + 1.0, t));
      onTrimChange(clipStart, Number(next.toFixed(2)), true);
    }
    setDragging(null);
    if (e.currentTarget.hasPointerCapture(e.pointerId)) {
      e.currentTarget.releasePointerCapture(e.pointerId);
    }
  };

  const bars = waveform.length > 0 ? waveform : Array.from({ length: 120 }, () => 0.25);

  return (
    <div className="timeline-dock">
      <div className="timeline-meta">
        <div className="trim-info">
          <span>
            IN <strong style={{ color: 'var(--text-primary)' }}>{formatTime(clipStart, true)}</strong>
          </span>
          <span>
            OUT <strong style={{ color: 'var(--text-primary)' }}>{formatTime(clipEnd, true)}</strong>
          </span>
          <span>
            LEN <strong style={{ color: 'var(--accent)' }}>{(clipEnd - clipStart).toFixed(1)}s</strong>
          </span>
        </div>
        <span>Drag amber handles to trim · Space to play · [ / ] set in &amp; out</span>
      </div>

      <div
        ref={trackRef}
        className="timeline-track"
        onPointerDown={(e) => handlePointerDown(e, 'scrub')}
        onPointerMove={handlePointerMove}
        onPointerUp={handlePointerUp}
        onPointerCancel={handlePointerUp}
      >
        <div className="waveform-bars">
          {bars.map((val, i) => {
            const pct = (i / bars.length) * 100;
            const inside = pct >= startPct && pct <= endPct;
            const played = inside && pct <= playPct;
            const cls = played ? 'wave-bar played' : inside ? 'wave-bar inside' : 'wave-bar';
            return (
              <div
                key={i}
                className={cls}
                style={{ height: `${Math.max(10, Math.round(val * 100))}%` }}
              />
            );
          })}
        </div>

        {otherClips.map((oc) => (
          <div
            key={oc.id}
            className="timeline-other-clip"
            style={{
              left: `${(oc.start / safeDur) * 100}%`,
              width: `${Math.max(1, ((oc.end - oc.start) / safeDur) * 100)}%`,
            }}
          />
        ))}

        <div
          className="timeline-region"
          style={{
            left: `${startPct}%`,
            width: `${Math.max(0.5, endPct - startPct)}%`,
          }}
        />

        <div
          className="trim-handle start"
          style={{ left: `${startPct}%` }}
          title="Drag In point"
          onPointerDown={(e) => handlePointerDown(e, 'start')}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
        />

        <div
          className="trim-handle end"
          style={{ left: `${endPct}%` }}
          title="Drag Out point"
          onPointerDown={(e) => handlePointerDown(e, 'end')}
          onPointerMove={handlePointerMove}
          onPointerUp={handlePointerUp}
        />

        <div className="playhead" style={{ left: `${playPct}%` }} />
      </div>
    </div>
  );
};
