/**
 * A short two-tone alert for a prohibited caller ringing (caller ID
 * decision 7), made with Web Audio so there's no sound file to load. Safari
 * only plays sound once the page has had a click or key press, and the
 * studio computer may have no speakers, so failing silently is fine.
 */
let context: AudioContext | null = null;

export function playAlertSound(): void {
  try {
    const AudioCtx =
      window.AudioContext ?? (window as unknown as { webkitAudioContext?: typeof AudioContext }).webkitAudioContext;
    if (!AudioCtx) return;
    context ??= new AudioCtx();
    void context.resume();
    const start = context.currentTime;
    [880, 660, 880, 660].forEach((frequency, i) => {
      const osc = context!.createOscillator();
      const gain = context!.createGain();
      osc.type = 'square';
      osc.frequency.value = frequency;
      const t = start + i * 0.18;
      gain.gain.setValueAtTime(0.0001, t);
      gain.gain.exponentialRampToValueAtTime(0.15, t + 0.02);
      gain.gain.exponentialRampToValueAtTime(0.0001, t + 0.16);
      osc.connect(gain).connect(context!.destination);
      osc.start(t);
      osc.stop(t + 0.17);
    });
  } catch {
    // No sound, no harm
  }
}
