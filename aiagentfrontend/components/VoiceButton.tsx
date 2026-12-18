"use client";
import { useEffect, useRef, useState } from "react";
import { Loader2, Mic, Square } from "lucide-react";
import { api } from "@/lib/api";
 
// Language picked on the Content page -> speech code
const SPEECH_LANG: Record<string, string> = {
  English: "en-IN", Hindi: "hi-IN", Telugu: "te-IN", Tamil: "ta-IN", Kannada: "kn-IN",
  Malayalam: "ml-IN", Marathi: "mr-IN", Bengali: "bn-IN", Gujarati: "gu-IN",
};
 
/* eslint-disable @typescript-eslint/no-explicit-any */
type Rec = any;
 
/**
 * Speak your prompt. Chrome and Edge type it live with the browser's own speech service (free).
 * Other browsers record the voice and the backend turns it into text with Groq Whisper.
 */
export function VoiceButton({ language, onText, onError, disabled }: {
  language: string; onText: (text: string, final: boolean) => void; onError: (msg: string) => void; disabled?: boolean;
}) {
  const [state, setState] = useState<"idle" | "listening" | "recording" | "working">("idle");
  const recRef = useRef<Rec>(null);
  const mediaRef = useRef<MediaRecorder | null>(null);
 
  useEffect(() => () => { recRef.current?.abort?.(); mediaRef.current?.stop(); }, []);
 
  function startSpeech(): boolean {
    const SR = (window as any).SpeechRecognition || (window as any).webkitSpeechRecognition;
    if (!SR) return false;
    const rec: Rec = new SR();
    rec.lang = SPEECH_LANG[language] ?? "en-IN";
    rec.continuous = true;
    rec.interimResults = true;
    rec.onresult = (e: any) => {
      let finalText = "", interim = "";
      for (let i = e.resultIndex; i < e.results.length; i++) {
        const t = e.results[i][0].transcript;
        if (e.results[i].isFinal) finalText += t; else interim += t;
      }
      if (finalText) onText(finalText.trim(), true);
      else if (interim) onText(interim.trim(), false);
    };
    rec.onerror = (e: any) => {
      if (e.error === "not-allowed" || e.error === "service-not-allowed") onError("Microphone blocked. Click the lock icon in the address bar and allow the microphone.");
      else if (e.error === "network") onError("Voice typing needs internet (Chrome sends the audio to Google to turn it into text).");
      else if (e.error !== "aborted" && e.error !== "no-speech") onError("Voice typing stopped: " + e.error);
    };
    rec.onend = () => { setState("idle"); onText("", true); };
    recRef.current = rec;
    rec.start();
    setState("listening");
    return true;
  }
 
  async function startRecording() {
    if (!navigator.mediaDevices?.getUserMedia) { onError("This browser cannot use the microphone. Use Chrome or Edge."); return; }
    try {
      const stream = await navigator.mediaDevices.getUserMedia({ audio: true });
      const mr = new MediaRecorder(stream);
      const chunks: Blob[] = [];
      mr.ondataavailable = (e) => { if (e.data.size) chunks.push(e.data); };
      mr.onstop = async () => {
        stream.getTracks().forEach((t) => t.stop());
        setState("working");
        try {
          const fd = new FormData();
          fd.append("file", new File(chunks, "voice.webm", { type: mr.mimeType || "audio/webm" }));
          fd.append("language", language);
          const { text } = await api<{ text: string }>("/transcribe", { method: "POST", body: fd });
          if (text) onText(text, true);
        } catch (e) { onError((e as Error).message); }
        finally { setState("idle"); }
      };
      mediaRef.current = mr;
      mr.start();
      setState("recording");
    } catch { onError("Microphone blocked. Click the lock icon in the address bar and allow the microphone."); }
  }
 
  function toggle() {
    if (state === "listening") { recRef.current?.stop(); return; }
    if (state === "recording") { mediaRef.current?.stop(); return; }
    if (state !== "idle") return;
    if (!startSpeech()) startRecording();
  }
 
  const live = state === "listening" || state === "recording";
  return (
    <button type="button" onClick={toggle} disabled={disabled || state === "working"}
      aria-label={live ? "Stop voice typing" : "Speak your idea"} title={live ? "Stop" : "Speak your idea"}
      className={`grid h-8 w-8 shrink-0 place-items-center rounded-full border transition disabled:opacity-50
        ${live ? "animate-pulse border-red-400 bg-red-500/30 text-red-100" : "border-violet-400/50 hover:bg-white/10"}`}>
      {state === "working" ? <Loader2 className="h-4 w-4 animate-spin" /> : live ? <Square className="h-3.5 w-3.5" /> : <Mic className="h-4 w-4" />}
    </button>
  );
}
 