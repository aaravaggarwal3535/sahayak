import { useRef } from "react";
import "./DocumentUpload.css";

/**
 * Simple drag-and-drop / click-to-upload for document verification.
 */
export default function DocumentUpload({ onUpload, disabled }) {
  const fileRef = useRef(null);

  const handleFile = (file) => {
    if (!file) return;
    onUpload(file);
  };

  const handleDrop = (e) => {
    e.preventDefault();
    const file = e.dataTransfer.files[0];
    handleFile(file);
  };

  return (
    <div
      className="doc-upload"
      onDragOver={(e) => e.preventDefault()}
      onDrop={handleDrop}
      onClick={() => fileRef.current?.click()}
      role="button"
      tabIndex={0}
    >
      <input
        ref={fileRef}
        type="file"
        accept="image/*,.pdf"
        hidden
        onChange={(e) => handleFile(e.target.files[0])}
        disabled={disabled}
      />
      <span className="upload-icon">📄</span>
      <span className="upload-text">
        Drop Aadhaar / PAN image here, or click to upload
      </span>
    </div>
  );
}
