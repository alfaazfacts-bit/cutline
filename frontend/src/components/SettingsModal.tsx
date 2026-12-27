import React, { useEffect, useState } from 'react';
import { Check, Loader2, X } from 'lucide-react';
import { api } from '../api';
import type { AppSettings, AspectRatio } from '../types';

interface SettingsModalProps {
  open: boolean;
  onClose: () => void;
  onToast: (msg: string, type?: 'ok' | 'error') => void;
}

export const SettingsModal: React.FC<SettingsModalProps> = ({ open, onClose, onToast }) => {
  const [form, setForm] = useState<AppSettings | null>(null);
  const [saving, setSaving] = useState(false);

  useEffect(() => {
    if (!open) return;
    api.getSettings().then(setForm).catch(() => onToast('Failed to load settings', 'error'));
  }, [open, onToast]);

  if (!open || !form) return null;

  const handleSave = async () => {
    setSaving(true);
    try {
      await api.updateSettings(form);
      onToast('Studio settings saved locally');
      onClose();
    } catch (e: unknown) {
      onToast(e instanceof Error ? e.message : 'Save failed', 'error');
    } finally {
      setSaving(false);
    }
  };

  return (
    <div className="modal-backdrop" onClick={onClose}>
      <div className="modal-card" onClick={(e) => e.stopPropagation()}>
        <div className="modal-head">
          <h2>Studio Settings</h2>
          <button className="btn-icon" onClick={onClose} aria-label="Close settings">
            <X size={16} />
          </button>
        </div>

        <div className="modal-body">
          <div className="hint-text">
            Cutline works locally with zero API keys using audio energy detection and ffmpeg rendering.
            Add optional keys below (stored only in your local server&apos;s <span className="mono">data/settings.json</span>) to enable cloud transcription and LLM viral hook selection.
          </div>

          <div>
            <label className="field-label">Transcription Engine</label>
            <select
              className="select"
              value={form.transcriptionProvider}
              onChange={(e) => setForm({ ...form, transcriptionProvider: e.target.value as AppSettings['transcriptionProvider'] })}
            >
              <option value="auto">Auto (use key if configured, else local)</option>
              <option value="openai">OpenAI Whisper API</option>
              <option value="deepgram">Deepgram Nova-2</option>
              <option value="local">Local only (no cloud calls)</option>
            </select>
          </div>

          <div>
            <label className="field-label">Highlight Finder LLM</label>
            <select
              className="select"
              value={form.llmProvider}
              onChange={(e) => setForm({ ...form, llmProvider: e.target.value as AppSettings['llmProvider'] })}
            >
              <option value="auto">Auto (OpenAI / Gemini if key set)</option>
              <option value="openai">OpenAI GPT-4o mini</option>
              <option value="gemini">Google Gemini 2.0 Flash</option>
            </select>
          </div>

          <div className="divider" />

          <div>
            <label className="field-label">
              <span>OpenAI API Key</span>
              {form.openaiApiKeySet && <span style={{ color: 'var(--score-high)' }}>Configured</span>}
            </label>
            <input
              className="input mono"
              type="password"
              placeholder="sk-..."
              value={form.openaiApiKey}
              onChange={(e) => setForm({ ...form, openaiApiKey: e.target.value })}
            />
          </div>

          <div>
            <label className="field-label">
              <span>Google Gemini API Key</span>
              {form.geminiApiKeySet && <span style={{ color: 'var(--score-high)' }}>Configured</span>}
            </label>
            <input
              className="input mono"
              type="password"
              placeholder="AIza..."
              value={form.geminiApiKey}
              onChange={(e) => setForm({ ...form, geminiApiKey: e.target.value })}
            />
          </div>

          <div>
            <label className="field-label">
              <span>Deepgram API Key</span>
              {form.deepgramApiKeySet && <span style={{ color: 'var(--score-high)' }}>Configured</span>}
            </label>
            <input
              className="input mono"
              type="password"
              placeholder="Optional — fast word timestamps"
              value={form.deepgramApiKey}
              onChange={(e) => setForm({ ...form, deepgramApiKey: e.target.value })}
            />
          </div>

          <div className="divider" />

          <div style={{ display: 'grid', gridTemplateColumns: '1fr 1fr', gap: 12 }}>
            <div>
              <label className="field-label">Default Aspect Ratio</label>
              <select
                className="select"
                value={form.defaultAspectRatio}
                onChange={(e) => setForm({ ...form, defaultAspectRatio: e.target.value as AspectRatio })}
              >
                <option value="9:16">9:16 (Reels / Shorts)</option>
                <option value="4:5">4:5 (Feed Portrait)</option>
                <option value="1:1">1:1 (Square)</option>
                <option value="16:9">16:9 (Landscape)</option>
              </select>
            </div>
            <div>
              <label className="field-label">Default Export Quality</label>
              <select
                className="select"
                value={form.defaultQuality}
                onChange={(e) => setForm({ ...form, defaultQuality: e.target.value as '1080p' | '720p' })}
              >
                <option value="1080p">1080p Crisp</option>
                <option value="720p">720p Fast</option>
              </select>
            </div>
          </div>
        </div>

        <div className="modal-foot">
          <button className="btn btn-secondary" onClick={onClose}>
            Cancel
          </button>
          <button id="save-settings-btn" className="btn btn-accent" onClick={handleSave} disabled={saving}>
            {saving ? <Loader2 size={14} className="spin" /> : <Check size={14} />}
            Save Settings
          </button>
        </div>
      </div>
    </div>
  );
};
