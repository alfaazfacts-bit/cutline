export interface WordTiming {
  word: string;
  start: number;
  end: number;
}

export interface ScoreBreakdown {
  hook: number;
  flow: number;
  value: number;
  share: number;
}

export type AspectRatio = '9:16' | '4:5' | '1:1' | '16:9';
export type LayoutMode = 'crop' | 'fit_blur' | 'split_focus';
export type CaptionPosition = 'top' | 'center' | 'bottom';

export interface ClipItem {
  id: string;
  title: string;
  hook: string;
  reason: string;
  start: number;
  end: number;
  score: number;
  breakdown: ScoreBreakdown;
  hashtags: string[];
  aspectRatio: AspectRatio;
  layout: LayoutMode;
  focusX: number;
  captionStyle: string;
  captionPosition: CaptionPosition;
  fontSizeMult: number;
  highlightColor: string;
  burnHookTitle: boolean;
  words: WordTiming[];
  thumbUrl?: string;
  starred?: boolean;
}

export interface ProjectSummary {
  id: string;
  title: string;
  sourceType: 'demo' | 'upload' | 'url';
  thumbUrl?: string;
  videoUrl?: string;
  duration: number;
  width: number;
  height: number;
  fps: number;
  clipCount: number;
  topScore: number;
  createdAt: number;
}

export interface ProjectDetail {
  id: string;
  title: string;
  sourceType: 'demo' | 'upload' | 'url';
  sourceUrl?: string;
  filePath: string;
  videoUrl: string;
  thumbUrl: string;
  duration: number;
  width: number;
  height: number;
  fps: number;
  hasAudio: boolean;
  sizeBytes: number;
  waveform: number[];
  transcriptionProvider: string;
  transcriptText: string;
  words: WordTiming[];
  clips: ClipItem[];
  createdAt: number;
}

export interface ExportRecord {
  id: string;
  projectId: string;
  projectTitle: string;
  clipId: string;
  clipTitle: string;
  aspectRatio: AspectRatio;
  quality: '1080p' | '720p';
  captionStyle: string;
  burnCaptions: boolean;
  status: 'queued' | 'rendering' | 'done' | 'error';
  progress: number;
  fileName?: string;
  downloadUrl?: string;
  width?: number;
  height?: number;
  duration?: number;
  sizeBytes?: number;
  error?: string;
  createdAt: number;
}

export interface AppSettings {
  transcriptionProvider: 'auto' | 'openai' | 'deepgram' | 'local';
  llmProvider: 'auto' | 'openai' | 'gemini';
  openaiApiKey: string;
  geminiApiKey: string;
  deepgramApiKey: string;
  openaiApiKeySet?: boolean;
  geminiApiKeySet?: boolean;
  deepgramApiKeySet?: boolean;
  defaultAspectRatio: AspectRatio;
  defaultCaptionStyle: string;
  defaultQuality: '1080p' | '720p';
  defaultBrandColor: string;
  burnHookTitle: boolean;
  autoRemoveSilence: boolean;
  clipTargetMin: number;
  clipTargetMax: number;
}

export interface CaptionStylePreset {
  label: string;
  font: string;
  uppercase: boolean;
  primary: string;
  highlight: string;
  outline: string;
  back: string;
  border_style: number;
  words_per_line: number;
  size_scale: number;
}

export const CAPTION_STYLES: Record<string, CaptionStylePreset> = {
  kinetic_amber: {
    label: 'Kinetic Amber',
    font: "'Instrument Sans', sans-serif",
    uppercase: true,
    primary: '#FFFFFF',
    highlight: '#F5B041',
    outline: '#0B0C0E',
    back: 'transparent',
    border_style: 1,
    words_per_line: 3,
    size_scale: 1.0,
  },
  studio_clean: {
    label: 'Studio Clean',
    font: "'Instrument Sans', sans-serif",
    uppercase: false,
    primary: '#F6F5F1',
    highlight: '#F5D08A',
    outline: '#121316',
    back: 'transparent',
    border_style: 1,
    words_per_line: 4,
    size_scale: 0.88,
  },
  hormozi_pop: {
    label: 'Impact Lime',
    font: "'Instrument Sans', sans-serif",
    uppercase: true,
    primary: '#FFFFFF',
    highlight: '#4ADE80',
    outline: '#050506',
    back: 'transparent',
    border_style: 1,
    words_per_line: 3,
    size_scale: 1.05,
  },
  minimal_pill: {
    label: 'Minimal Box',
    font: "'Instrument Sans', sans-serif",
    uppercase: false,
    primary: '#F4F3EF',
    highlight: '#F5B041',
    outline: '#14161A',
    back: 'rgba(18, 20, 24, 0.82)',
    border_style: 3,
    words_per_line: 5,
    size_scale: 0.82,
  },
  editorial_serif: {
    label: 'Editorial Serif',
    font: "'Playfair Display', Georgia, serif",
    uppercase: false,
    primary: '#FAF8F3',
    highlight: '#E8A838',
    outline: '#0E0E10',
    back: 'transparent',
    border_style: 1,
    words_per_line: 4,
    size_scale: 0.94,
  },
  coral_punch: {
    label: 'Coral Punch',
    font: "'Instrument Sans', sans-serif",
    uppercase: true,
    primary: '#FFFFFF',
    highlight: '#FF6B4A',
    outline: '#0A0A0B',
    back: 'transparent',
    border_style: 1,
    words_per_line: 3,
    size_scale: 0.98,
  },
};
