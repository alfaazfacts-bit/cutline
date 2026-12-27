import React, { useEffect, useMemo, useRef } from 'react';
import { CAPTION_STYLES } from '../types';
import type { ClipItem, WordTiming } from '../types';

interface VideoStageProps {
  videoUrl: string;
  videoRef: React.RefObject<HTMLVideoElement | null>;
  clip: ClipItem;
  currentTime: number;
  isPlaying: boolean;
  muted: boolean;
  loopClip: boolean;
  onTimeUpdate: (t: number) => void;
  onTogglePlay: () => void;
}

function groupWords(words: WordTiming[], perLine: number): WordTiming[][] {
  const groups: WordTiming[][] = [];
  let cur: WordTiming[] = [];
  for (const w of words) {
    if (!w.word.trim()) continue;
    cur.push(w);
    const ends = /[.!?]$/.test(w.word.trim());
    if (cur.length >= perLine || (ends && cur.length >= 2)) {
      groups.push(cur);
      cur = [];
    }
  }
  if (cur.length) groups.push(cur);
  return groups;
}

export const VideoStage: React.FC<VideoStageProps> = ({
  videoUrl,
  videoRef,
  clip,
  currentTime,
  isPlaying,
  muted,
  loopClip,
  onTimeUpdate,
  onTogglePlay,
}) => {
  const bgVideoRef = useRef<HTMLVideoElement>(null);
  const splitTopRef = useRef<HTMLVideoElement>(null);
  const splitBotRef = useRef<HTMLVideoElement>(null);

  const preset = CAPTION_STYLES[clip.captionStyle] || CAPTION_STYLES.kinetic_amber;
  const highlightHex = clip.highlightColor || preset.highlight;

  const arClass =
    clip.aspectRatio === '4:5'
      ? 'ar-4-5'
      : clip.aspectRatio === '1:1'
        ? 'ar-1-1'
        : clip.aspectRatio === '16:9'
          ? 'ar-16-9'
          : 'ar-9-16';

  const groups = useMemo(() => {
    const clipWords = (clip.words || []).filter((w) => w.end > clip.start && w.start < clip.end);
    return groupWords(clipWords, preset.words_per_line);
  }, [clip.words, clip.start, clip.end, preset.words_per_line]);

  const activeGroup = useMemo(() => {
    return groups.find((g) => currentTime >= g[0].start - 0.15 && currentTime <= g[g.length - 1].end + 0.25);
  }, [groups, currentTime]);

  const activeWordIdx = useMemo(() => {
    if (!activeGroup) return -1;
    const exact = activeGroup.findIndex((w) => currentTime >= w.start && currentTime <= w.end);
    if (exact >= 0) return exact;
    // Highlight nearest preceding word inside the line
    let best = 0;
    for (let i = 0; i < activeGroup.length; i++) {
      if (currentTime >= activeGroup[i].start) best = i;
    }
    return best;
  }, [activeGroup, currentTime]);

  const showHook =
    clip.burnHookTitle &&
    clip.hook.trim().length > 0 &&
    currentTime >= clip.start &&
    currentTime <= clip.start + 3.6;

  // Keep secondary video mirrors (fit_blur background / split_focus panes) synced
  useEffect(() => {
    const sync = (mirror: HTMLVideoElement | null) => {
      if (!mirror) return;
      if (Math.abs(mirror.currentTime - currentTime) > 0.18) {
        mirror.currentTime = currentTime;
      }
      if (isPlaying && mirror.paused) {
        mirror.play().catch(() => {});
      } else if (!isPlaying && !mirror.paused) {
        mirror.pause();
      }
    };
    sync(bgVideoRef.current);
    sync(splitTopRef.current);
    sync(splitBotRef.current);
  }, [currentTime, isPlaying, clip.layout]);

  const handleTime = () => {
    const v = videoRef.current;
    if (!v) return;
    if (loopClip && v.currentTime >= clip.end) {
      v.currentTime = clip.start;
      onTimeUpdate(clip.start);
      return;
    }
    onTimeUpdate(v.currentTime);
  };

  const baseFontPx =
    (clip.aspectRatio === '16:9' ? 24 : 21) * preset.size_scale * (clip.fontSizeMult || 1.0);

  return (
    <div className="stage-viewport">
      <div className={`stage-frame ${arClass}`} onClick={onTogglePlay} style={{ cursor: 'pointer' }}>
        {clip.layout === 'fit_blur' ? (
          <>
            <video
              ref={bgVideoRef}
              src={videoUrl}
              className="stage-video-bg"
              muted
              playsInline
              preload="auto"
            />
            <video
              ref={videoRef}
              src={videoUrl}
              className="stage-video-fg"
              muted={muted}
              playsInline
              preload="auto"
              onTimeUpdate={handleTime}
            />
          </>
        ) : clip.layout === 'split_focus' && clip.aspectRatio !== '16:9' ? (
          <div className="split-stack">
            <div className="split-pane left">
              <video ref={splitTopRef} src={videoUrl} muted playsInline preload="auto" />
            </div>
            <div className="split-divider" />
            <div className="split-pane right">
              <video ref={splitBotRef} src={videoUrl} muted playsInline preload="auto" />
            </div>
            {/* Hidden master clock video */}
            <video
              ref={videoRef}
              src={videoUrl}
              muted={muted}
              playsInline
              preload="auto"
              onTimeUpdate={handleTime}
              style={{ position: 'absolute', width: 1, height: 1, opacity: 0, pointerEvents: 'none' }}
            />
          </div>
        ) : (
          <video
            ref={videoRef}
            src={videoUrl}
            className="stage-video"
            style={{ objectPosition: `${clip.focusX ?? 50}% 50%` }}
            muted={muted}
            playsInline
            preload="auto"
            onTimeUpdate={handleTime}
          />
        )}

        {showHook && (
          <div className="stage-hook-banner">
            <span style={{ background: highlightHex }}>{clip.hook}</span>
          </div>
        )}

        {activeGroup && (
          <div className={`stage-captions pos-${clip.captionPosition || 'bottom'}`}>
            <div
              className="caption-line"
              style={{
                fontFamily: preset.font,
                fontSize: `${baseFontPx}px`,
                background: preset.border_style === 3 ? preset.back : 'transparent',
                padding: preset.border_style === 3 ? '7px 14px' : '0',
                borderRadius: preset.border_style === 3 ? '10px' : '0',
                textTransform: preset.uppercase ? 'uppercase' : 'none',
                textShadow:
                  preset.border_style === 1
                    ? '0 2px 10px rgba(0,0,0,0.85), 0 0 3px #000, 1.5px 1.5px 0 #000, -1.5px -1.5px 0 #000, 1.5px -1.5px 0 #000, -1.5px 1.5px 0 #000'
                    : 'none',
              }}
            >
              {activeGroup.map((w, i) => {
                const isActive = i === activeWordIdx;
                return (
                  <span
                    key={`${w.start}-${i}`}
                    className={`caption-word${isActive ? ' active' : ''}`}
                    style={{ color: isActive ? highlightHex : preset.primary }}
                  >
                    {w.word}
                  </span>
                );
              })}
            </div>
          </div>
        )}
      </div>
    </div>
  );
};
