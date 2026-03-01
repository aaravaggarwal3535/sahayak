import { useState, useEffect, useCallback } from "react";
import StatusPanel from "./components/StatusPanel";
import ChatWindow from "./components/ChatWindow";
import VoiceInput from "./components/VoiceInput";
import DocumentUpload from "./components/DocumentUpload";
import FormFillPanel from "./components/FormFillPanel";
import {
  sendMessage,
  verifyDocument,
  submitFormFill,
  healthCheck,
} from "./services/api";
import "./App.css";

function App() {
  const [messages, setMessages] = useState([]);
  const [language, setLanguage] = useState("hi-IN");
  const [sessionId, setSessionId] = useState(null);
  const [isLoading, setIsLoading] = useState(false);
  const [lastMeta, setLastMeta] = useState(null);
  const [backendStatus, setBackendStatus] = useState("unknown");
  const [showUpload, setShowUpload] = useState(false);
  const [formFillData, setFormFillData] = useState(null); // { missingFields, portalName, plan }

  // Health-check on mount
  useEffect(() => {
    healthCheck()
      .then(() => setBackendStatus("ok"))
      .catch(() => setBackendStatus("offline"));
  }, []);

  // ── Send a chat message ───────────────────────────────────────────
  const handleSend = useCallback(
    async (text) => {
      // Append user message immediately
      setMessages((prev) => [...prev, { role: "user", text }]);
      setIsLoading(true);

      try {
        const data = await sendMessage({
          message: text,
          language,
          sessionId,
        });

        setSessionId(data.session_id);

        const meta = {
          intent: data.intent,
          confidence: data.confidence,
        };
        setLastMeta(meta);

        // Check if Doer needs user input before it can fill the form
        const wo = data.worker_output || {};
        if (wo.execution_status === "needs_input" && wo.missing_fields) {
          setFormFillData({
            missingFields: wo.missing_fields,
            portalName: wo.portal_name || "Government Portal",
            plan: wo.plan,
          });
          setMessages((prev) => [
            ...prev,
            {
              role: "assistant",
              text: `I can fill the ${wo.portal_name || "form"} for you! Please provide the required details below.`,
              meta,
            },
          ]);
        } else {
          setMessages((prev) => [
            ...prev,
            { role: "assistant", text: data.response, meta },
          ]);

          // If automation completed, show screenshot info
          if (wo.execution_status === "completed") {
            setMessages((prev) => [
              ...prev,
              {
                role: "assistant",
                text: `✅ Form filled successfully on ${wo.page_title || "the portal"}! ${
                  wo.screenshots?.length
                    ? `(${wo.screenshots.length} screenshot(s) captured)`
                    : ""
                }`,
                meta: { intent: "doer" },
              },
            ]);
          }
        }
      } catch (err) {
        setMessages((prev) => [
          ...prev,
          {
            role: "assistant",
            text: `Error: ${err.message}`,
            meta: { intent: "unclear" },
          },
        ]);
      } finally {
        setIsLoading(false);
      }
    },
    [language, sessionId]
  );

  // ── Submit form fields for Doer Phase 2 ───────────────────────────
  const handleFormFill = useCallback(
    async (filledFields) => {
      if (!formFillData?.plan) return;

      setMessages((prev) => [
        ...prev,
        {
          role: "user",
          text: `📋 Submitted form details: ${Object.keys(filledFields).join(", ")}`,
        },
      ]);
      setIsLoading(true);
      setFormFillData(null);

      try {
        const data = await submitFormFill({
          sessionId,
          language,
          plan: formFillData.plan,
          filledFields,
        });

        setSessionId(data.session_id);

        const wo = data.worker_output || {};
        const status = wo.execution_status || "unknown";
        const meta = { intent: "doer", confidence: 1.0 };
        setLastMeta(meta);

        if (status === "completed") {
          setMessages((prev) => [
            ...prev,
            {
              role: "assistant",
              text:
                data.response ||
                `✅ Form filled successfully! Completed ${wo.steps_completed}/${wo.total_steps} steps on ${wo.page_title || "the portal"}.`,
              meta,
            },
          ]);
        } else {
          setMessages((prev) => [
            ...prev,
            {
              role: "assistant",
              text:
                data.response ||
                `Form filling ${status}. ${wo.error || ""}`,
              meta,
            },
          ]);
        }
      } catch (err) {
        setMessages((prev) => [
          ...prev,
          {
            role: "assistant",
            text: `Form filling error: ${err.message}`,
            meta: { intent: "doer" },
          },
        ]);
      } finally {
        setIsLoading(false);
      }
    },
    [formFillData, sessionId, language]
  );

  // ── Upload a document for verification ────────────────────────────
  const handleUpload = useCallback(
    async (file) => {
      setMessages((prev) => [
        ...prev,
        { role: "user", text: `📄 Uploaded: ${file.name}` },
      ]);
      setIsLoading(true);
      setShowUpload(false);

      try {
        const data = await verifyDocument({ file, language, sessionId });

        setSessionId(data.session_id);

        const meta = { intent: "verifier", confidence: 1.0 };
        setLastMeta(meta);

        setMessages((prev) => [
          ...prev,
          { role: "assistant", text: data.response, meta },
        ]);
      } catch (err) {
        setMessages((prev) => [
          ...prev,
          {
            role: "assistant",
            text: `Verification error: ${err.message}`,
            meta: { intent: "verifier" },
          },
        ]);
      } finally {
        setIsLoading(false);
      }
    },
    [language, sessionId]
  );

  return (
    <div className="app">
      <StatusPanel
        isLoading={isLoading}
        lastMeta={lastMeta}
        backendStatus={backendStatus}
      />

      <ChatWindow messages={messages} language={language} />

      {/* Doer: form-fill panel when user input is needed */}
      {formFillData && (
        <FormFillPanel
          missingFields={formFillData.missingFields}
          portalName={formFillData.portalName}
          onSubmit={handleFormFill}
          onCancel={() => setFormFillData(null)}
          disabled={isLoading}
        />
      )}

      {showUpload && (
        <DocumentUpload onUpload={handleUpload} disabled={isLoading} />
      )}

      <div className="bottom-bar">
        <button
          className="upload-toggle"
          onClick={() => setShowUpload((v) => !v)}
          title="Upload document for verification"
        >
          📎
        </button>
        <VoiceInput
          onSend={handleSend}
          language={language}
          onLanguageChange={setLanguage}
          disabled={isLoading}
        />
      </div>
    </div>
  );
}

export default App;
