/**
 * Speech defaults the Settings page offers.
 *
 * Mirrors `Backend/imagine/services/catalog.py::TTS_MODELS` (OpenRouter has
 * no discovery endpoint for speech models, so the list is curated on both
 * sides). `voices: []` means the model takes a free-form voice id (Kokoro,
 * Qwen, Simba) — rendered as a text field; a non-empty list renders as chips.
 * Blank model/voice everywhere means the platform default (Kokoro + af_heart,
 * see `voice/tts.py::DEFAULT_TTS_*`).
 */

export interface TtsModel {
  id: string;
  name: string;
  description: string;
  voices: string[];
}

export const TTS_MODELS: TtsModel[] = [
  {
    id: 'google/gemini-3.8-flash-tts',
    name: 'Gemini 3.8 Flash TTS',
    description: 'Expressive, multi-speaker capable, with a fixed voice list.',
    voices: ['Puck', 'Charon', 'Kore', 'Fenrir', 'Aoede'],
  },
  {
    id: 'qwen/qwen-audio-3.1-tts-plus',
    name: 'Qwen-Audio-3.1-TTS Plus',
    description: 'Top-rated voice; takes style instructions and emotion tags.',
    voices: [],
  },
  {
    id: 'speechify/simba-3.5',
    name: 'Speechify Simba 3.5',
    description: 'Near the top on quality at under half the price; 48 languages.',
    voices: [],
  },
  {
    id: 'hexgrad/kokoro-82m',
    name: 'Kokoro 82M (platform default)',
    description: 'Small open-weight TTS — by far the cheapest, for bulk narration.',
    voices: [],
  },
];

export function ttsVoices(modelId: string): string[] {
  return TTS_MODELS.find((m) => m.id === modelId)?.voices ?? [];
}
