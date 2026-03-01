import { useEffect, useRef } from "react";
import { speak } from "../utils/tts";
import "./ChatWindow.css";

/**
 * Renders the conversation between the user and Sahayak.
 * Each message has: { role: "user" | "assistant", text, meta? }
 */
export default function ChatWindow({ messages, language }) {
  const bottomRef = useRef(null);

  // Auto-scroll to the latest message
  useEffect(() => {
    bottomRef.current?.scrollIntoView({ behavior: "smooth" });
  }, [messages]);

  const handleSpeak = (text) => {
    speak(text, language);
  };

  return (
    <div className="chat-window">
      {messages.length === 0 && (
        <div className="empty-state">
          <div className="empty-icon">🏛️</div>
          <h2>Sahayak</h2>
          <p>Agentic Bureaucracy Navigator</p>
          <div className="hints">
            <div className="hint" title="Researcher">
              <span className="hint-icon">📚</span>
              <span>"PM-KISAN योजना के लिए क्या पात्रता है?"</span>
            </div>
            <div className="hint" title="Doer">
              <span className="hint-icon">📝</span>
              <span>"Ayushman Bharat का फॉर्म भर दो"</span>
            </div>
            <div className="hint" title="Verifier">
              <span className="hint-icon">🔍</span>
              <span>"मेरा Aadhaar card सही है या नहीं?"</span>
            </div>
          </div>
        </div>
      )}

      {messages.map((msg, i) => (
        <div key={i} className={`message ${msg.role}`}>
          <div className="message-bubble">
            {/* Agent badge */}
            {msg.meta?.intent && msg.role === "assistant" && (
              <span className={`agent-badge ${msg.meta.intent}`}>
                {msg.meta.intent === "researcher" && "📚 Researcher"}
                {msg.meta.intent === "doer" && "📝 Doer"}
                {msg.meta.intent === "verifier" && "🔍 Verifier"}
                {msg.meta.intent === "unclear" && "❓ Clarification"}
                {msg.meta.confidence != null && (
                  <span className="confidence">
                    {Math.round(msg.meta.confidence * 100)}%
                  </span>
                )}
              </span>
            )}

            <p className="message-text">{msg.text}</p>

            {/* TTS button for assistant messages */}
            {msg.role === "assistant" && (
              <button
                className="tts-btn"
                onClick={() => handleSpeak(msg.text)}
                title="Read aloud"
              >
                🔊
              </button>
            )}
          </div>
        </div>
      ))}

      <div ref={bottomRef} />
    </div>
  );
}
