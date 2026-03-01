import { useState } from "react";
import "./FormFillPanel.css";

/**
 * Well-known options for common Indian government form fields.
 * Used as fallback when the LLM plan doesn't supply options.
 */
const FIELD_OPTIONS = {
  gender: ["Male", "Female", "Other", "Prefer not to say"],
  sex: ["Male", "Female", "Other"],
  category: ["General", "OBC", "SC", "ST", "EWS"],
  caste: ["General", "OBC", "SC", "ST", "EWS"],
  religion: [
    "Hindu", "Muslim", "Christian", "Sikh", "Buddhist",
    "Jain", "Parsi", "Other",
  ],
  state: [
    "Andhra Pradesh", "Arunachal Pradesh", "Assam", "Bihar",
    "Chhattisgarh", "Goa", "Gujarat", "Haryana", "Himachal Pradesh",
    "Jharkhand", "Karnataka", "Kerala", "Madhya Pradesh", "Maharashtra",
    "Manipur", "Meghalaya", "Mizoram", "Nagaland", "Odisha", "Punjab",
    "Rajasthan", "Sikkim", "Tamil Nadu", "Telangana", "Tripura",
    "Uttar Pradesh", "Uttarakhand", "West Bengal",
    "Andaman & Nicobar Islands", "Chandigarh", "Dadra & Nagar Haveli",
    "Daman & Diu", "Delhi", "Jammu & Kashmir", "Ladakh", "Lakshadweep",
    "Puducherry",
  ],
  "marital status": ["Unmarried", "Married", "Widowed", "Divorced", "Separated"],
  "employment status": [
    "Employed", "Self-Employed", "Unemployed", "Student", "Homemaker", "Retired",
  ],
  "land type": ["Irrigated", "Unirrigated", "Both"],
  "bank account type": ["Savings", "Current", "Jan Dhan"],
  "id proof type": ["Aadhaar", "PAN", "Voter ID", "Driving License", "Passport"],
  "address proof type": [
    "Aadhaar", "Voter ID", "Ration Card", "Utility Bill", "Passport",
  ],
  "document type": [
    "Aadhaar", "PAN", "Voter ID", "Ration Card", "Driving License", "Passport",
  ],
};

/**
 * Look up options for a field by matching its label to known patterns.
 */
function getOptionsForLabel(label) {
  const lower = label.toLowerCase();
  for (const [key, opts] of Object.entries(FIELD_OPTIONS)) {
    if (lower.includes(key)) return opts;
  }
  return null;
}

/**
 * Dynamic form panel — renders fields that the Doer agent
 * needs from the user before it can fill a government form.
 *
 * Props:
 *   missingFields: { [label]: { description, type, options? } }
 *   portalName: string
 *   onSubmit: (filledFields: { [label]: value }) => void
 *   onCancel: () => void
 *   disabled: boolean
 */
export default function FormFillPanel({
  missingFields,
  portalName,
  onSubmit,
  onCancel,
  disabled,
}) {
  const [values, setValues] = useState(() => {
    const init = {};
    for (const label of Object.keys(missingFields)) {
      init[label] = "";
    }
    return init;
  });

  const handleChange = (label, val) => {
    setValues((prev) => ({ ...prev, [label]: val }));
  };

  const allFilled = Object.values(values).every((v) => v.trim() !== "");

  const handleSubmit = (e) => {
    e.preventDefault();
    if (allFilled) onSubmit(values);
  };

  return (
    <div className="form-fill-panel">
      <div className="form-header">
        <span className="form-icon">📝</span>
        <div>
          <h3>Form Details Required</h3>
          <p className="portal-name">{portalName}</p>
        </div>
      </div>

      <p className="form-description">
        Sahayak needs the following details to fill the form on your behalf.
        Your information is used only for this form submission.
      </p>

      <form onSubmit={handleSubmit}>
        {Object.entries(missingFields).map(([label, info]) => {
          // Determine options: from plan first, then hardcoded fallback
          const planOptions = Array.isArray(info.options) && info.options.length > 0
            ? info.options
            : getOptionsForLabel(label);

          // Render as select when we have options or the type says so
          const isSelect = info.type === "select" || (planOptions && planOptions.length > 0);

          return (
            <div key={label} className="form-field">
              <label htmlFor={`field-${label}`}>
                {label}
                {info.description && (
                  <span className="field-hint">{info.description}</span>
                )}
              </label>

              {isSelect && planOptions ? (
                <select
                  id={`field-${label}`}
                  value={values[label]}
                  onChange={(e) => handleChange(label, e.target.value)}
                  disabled={disabled}
                >
                  <option value="">— Select —</option>
                  {planOptions.map((opt) => (
                    <option key={opt} value={opt}>
                      {opt}
                    </option>
                  ))}
                </select>
              ) : info.type === "checkbox" ? (
                <input
                  id={`field-${label}`}
                  type="checkbox"
                  checked={values[label] === "true"}
                  onChange={(e) =>
                    handleChange(label, e.target.checked ? "true" : "false")
                  }
                  disabled={disabled}
                />
              ) : (
                <input
                  id={`field-${label}`}
                  type={
                    label.toLowerCase().includes("phone") ||
                    label.toLowerCase().includes("mobile") ||
                    label.toLowerCase().includes("aadhaar")
                      ? "tel"
                      : label.toLowerCase().includes("email")
                      ? "email"
                      : label.toLowerCase().includes("date") ||
                        label.toLowerCase().includes("dob") ||
                        label.toLowerCase().includes("birth")
                      ? "date"
                      : "text"
                  }
                  placeholder={info.description || label}
                  value={values[label]}
                  onChange={(e) => handleChange(label, e.target.value)}
                  disabled={disabled}
                />
              )}
            </div>
          );
        })}

        <div className="form-actions">
          <button
            type="button"
            className="cancel-btn"
            onClick={onCancel}
            disabled={disabled}
          >
            Cancel
          </button>
          <button
            type="submit"
            className="submit-btn"
            disabled={disabled || !allFilled}
          >
            {disabled ? "Filling form…" : "Fill Form for Me →"}
          </button>
        </div>
      </form>
    </div>
  );
}
