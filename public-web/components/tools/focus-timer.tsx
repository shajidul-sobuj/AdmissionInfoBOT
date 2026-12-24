"use client";

import { useEffect, useRef, useState } from "react";
import { Pause, Play, RotateCcw, Volume2, VolumeX } from "lucide-react";
import { bnDigits } from "@/lib/dates";

type Phase = "focus" | "break";
const SECONDS: Record<Phase, number> = { focus: 25 * 60, break: 5 * 60 };
const PHASE_LABEL: Record<Phase, string> = { focus: "মনোযোগের সময়", break: "বিরতির সময়" };

function fmt(secs: number): string {
  const m = Math.floor(secs / 60);
  const s = secs % 60;
  return bnDigits(`${String(m).padStart(2, "0")}:${String(s).padStart(2, "0")}`);
}

function beep(ctx: AudioContext | null) {
  if (!ctx) return;
  try {
    const osc = ctx.createOscillator();
    const gain = ctx.createGain();
    osc.frequency.value = 880;
    gain.gain.value = 0.15;
    osc.connect(gain).connect(ctx.destination);
    osc.start();
    osc.stop(ctx.currentTime + 0.3);
  } catch {
    // sound is optional
  }
}

export function FocusTimer() {
  const [phase, setPhase] = useState<Phase>("focus");
  const [secs, setSecs] = useState(SECONDS.focus);
  const [running, setRunning] = useState(false);
  const [sound, setSound] = useState(false);
  // Wall-clock end of the current phase while running; timestamps keep it
  // accurate when background tabs throttle timers.
  const endAt = useRef(0);
  const phaseRef = useRef<Phase>("focus");
  const soundRef = useRef(false);
  const audio = useRef<AudioContext | null>(null);

  useEffect(() => {
    soundRef.current = sound;
  }, [sound]);

  useEffect(() => {
    if (!running) return;
    const id = setInterval(() => {
      const left = Math.ceil((endAt.current - Date.now()) / 1000);
      if (left > 0) {
        setSecs(left);
        return;
      }
      const next: Phase = phaseRef.current === "focus" ? "break" : "focus";
      phaseRef.current = next;
      endAt.current = Date.now() + SECONDS[next] * 1000;
      setPhase(next);
      setSecs(SECONDS[next]);
      if (soundRef.current) beep(audio.current);
    }, 250);
    return () => clearInterval(id);
  }, [running]);

  function start() {
    endAt.current = Date.now() + secs * 1000;
    setRunning(true);
  }
  function pause() {
    setSecs(Math.max(1, Math.ceil((endAt.current - Date.now()) / 1000)));
    setRunning(false);
  }
  function reset() {
    setRunning(false);
    phaseRef.current = "focus";
    setPhase("focus");
    setSecs(SECONDS.focus);
  }
  function toggleSound() {
    const on = !sound;
    setSound(on);
    if (on) {
      try {
        audio.current ??= new AudioContext(); // created on a user gesture
        beep(audio.current);
      } catch {
        // no WebAudio: the toggle just has no effect
      }
    }
  }

  const btnBase = "inline-flex min-h-11 items-center gap-2 rounded-full border px-5 font-semibold";
  const btn = `${btnBase} border-rule bg-surface hover:border-brand`;
  const btnPrimary = `${btnBase} border-brand bg-brand text-surface`;

  return (
    <section className="rounded-lg border border-rule bg-surface p-4" aria-labelledby="timer-h">
      <h2 id="timer-h" className="text-lg font-bold">
        ফোকাস টাইমার
      </h2>
      <p className="text-sm text-muted">২৫ মিনিট পড়া, ৫ মিনিট বিরতি।</p>
      <p className="mt-3 text-sm text-muted" aria-hidden="true">
        {PHASE_LABEL[phase]}
      </p>
      <p className="text-5xl font-bold leading-tight" aria-label={`বাকি ${fmt(secs)}`}>
        {fmt(secs)}
      </p>
      {/* Announced only when the phase changes, not every second. */}
      <p role="status" aria-live="polite" className="sr-only">
        {PHASE_LABEL[phase]}
      </p>
      <div className="mt-3 flex flex-wrap gap-2">
        {running ? (
          <button type="button" onClick={pause} className={btn}>
            <Pause size={20} aria-hidden="true" />
            থামান
          </button>
        ) : (
          <button type="button" onClick={start} className={btnPrimary}>
            <Play size={20} aria-hidden="true" />
            শুরু
          </button>
        )}
        <button type="button" onClick={reset} className={btn}>
          <RotateCcw size={20} aria-hidden="true" />
          রিসেট
        </button>
        <button type="button" onClick={toggleSound} aria-pressed={sound} className={btn}>
          {sound ? <Volume2 size={20} aria-hidden="true" /> : <VolumeX size={20} aria-hidden="true" />}
          {sound ? "শব্দ চালু" : "শব্দ বন্ধ"}
        </button>
      </div>
    </section>
  );
}
