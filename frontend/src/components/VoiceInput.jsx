import { useState, useRef } from "react";
import { useSpeechRecognition } from "../hooks/useSpeechRecognition";
import "./VoiceInput.css";

const LANGUAGES = [
  { code: "hi-IN", label: "हिन्दी" },
  { code: "en-IN", label: "English" },
  { code: "ta-IN", label: "தமிழ்" },
  { code: "bn-IN", label: "বাংলা" },
  { code: "te-IN", label: "తెలుగు" },
  { code: "mr-IN", label: "मराठी" },
];

export default function VoiceInput({ onSend, language, onLanguageChange, disabled }) {
  const [textInput, setTextInput] = useState("");
  const inputRef = useRef(null);

  const {
    isListening,
    transcript,
    startListening,
    stopListening,
    isSupported,
  } = useSpeechRecognition(language);

  const handleVoiceToggle = () => {
    if (isListening) {
      stopListening();
      // Send the transcript after stopping
      if (transcript.trim()) {
        onSend(transcript.trim());
      }
    } else {
      startListening();
    }
  };

  const handleTextSend = () => {
    const msg = textInput.trim();
    if (!msg) return;
    onSend(msg);
    setTextInput("");
    inputRef.current?.focus();
  };

  const handleKeyDown = (e) => {
    if (e.key === "Enter" && !e.shiftKey) {
      e.preventDefault();
      handleTextSend();
    }
  };

  return (
    <div className="voice-input">
      {/* Language selector */}
      <div className="language-bar">
        <label htmlFor="lang-select">भाषा / Language:</label>
        <select
          id="lang-select"
          value={language}
          onChange={(e) => onLanguageChange(e.target.value)}
        >
          {LANGUAGES.map((l) => (
            <option key={l.code} value={l.code}>
              {l.label}
            </option>
          ))}
        </select>
      </div>

      {/* Live transcript preview */}
      {isListening && (
        <div className="transcript-preview">
          <span className="pulse" />
          {transcript || "Listening…"}
        </div>
      )}

      {/* Input row */}
      <div className="input-row">
        {/* Mic button */}
        {isSupported && (
          <button
            className={`mic-btn ${isListening ? "listening" : ""}`}
            onClick={handleVoiceToggle}
            disabled={disabled}
            title={isListening ? "Stop listening" : "Start voice input"}
          >
            {isListening ? (
              <svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor">
                <rect x="6" y="6" width="12" height="12" rx="2" />
              </svg>
            ) : (
              <svg viewBox="0 0 24 24" width="22" height="22" fill="currentColor">
                <path d="M12 14a3 3 0 0 0 3-3V5a3 3 0 1 0-6 0v6a3 3 0 0 0 3 3zm5-3a5 5 0 0 1-10 0H5a7 7 0 0 0 6 6.93V21h2v-3.07A7 7 0 0 0 19 11h-2z" />
              </svg>
            )}
          </button>
        )}

        {/* Text input */}
        <input
          ref={inputRef}
          className="text-input"
          type="text"
          placeholder="Type or speak your question…"
          value={textInput}
          onChange={(e) => setTextInput(e.target.value)}
          onKeyDown={handleKeyDown}
          disabled={disabled || isListening}
        />

        {/* Send button */}
        <button
          className="send-btn"
          onClick={handleTextSend}
          disabled={disabled || !textInput.trim()}
          title="Send"
        >
          <svg viewBox="0 0 24 24" width="20" height="20" fill="currentColor">
            <path d="M2.01 21L23 12 2.01 3 2 10l15 2-15 2z" />
          </svg>
        </button>
      </div>
    </div>
  );
}
