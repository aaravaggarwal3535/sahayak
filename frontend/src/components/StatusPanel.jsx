import "./StatusPanel.css";

/**
 * Shows connection status and the last agent routing decision.
 */
export default function StatusPanel({ isLoading, lastMeta, backendStatus }) {
  return (
    <header className="status-panel">
      <div className="brand">
        <span className="brand-icon">🏛️</span>
        <span className="brand-name">Sahayak</span>
        <span className="brand-tag">सहायक</span>
      </div>

      <div className="status-indicators">
        {/* Backend connection */}
        <span className={`dot ${backendStatus === "ok" ? "green" : "red"}`} />
        <span className="status-label">
          {backendStatus === "ok" ? "Connected" : "Offline"}
        </span>

        {/* Loading spinner */}
        {isLoading && <span className="spinner" />}

        {/* Last routing info */}
        {lastMeta?.intent && (
          <span className={`route-chip ${lastMeta.intent}`}>
            {lastMeta.intent}
          </span>
        )}
      </div>
    </header>
  );
}
