import { useAccessibility } from "../../context/AccessibilityContext.jsx";
import { CONTRAST_OPTIONS, MOTION_OPTIONS, TEXT_SCALES } from "../../utils/preferences.js";

const MOTION_LABELS = { system: "Follow my device", reduce: "Reduce motion", allow: "Allow motion" };
const SCALE_LABELS = { 100: "Standard", 115: "Large", 130: "Largest" };

function RadioGroup({ legend, name, options, labels, value, onChange }) {
  return (
    <fieldset className="space-y-1">
      <legend className="text-sm font-medium">{legend}</legend>
      {options.map((option) => (
        <label key={option} className="flex items-center gap-2 text-sm">
          <input
            type="radio"
            name={name}
            value={option}
            checked={value === option}
            onChange={() => onChange(option)}
          />
          {labels[option]}
        </label>
      ))}
    </fieldset>
  );
}

/** A disclosure panel: works with the keyboard and screen readers without any extra script. */
export default function DisplaySettings() {
  const { preferences, setPreference } = useAccessibility();
  return (
    <details className="relative">
      <summary className="cursor-pointer list-none rounded-md border border-hud-border px-3 py-1.5 text-sm hover:bg-hud-panel [&::-webkit-details-marker]:hidden">
        Display settings
      </summary>
      <div className="absolute right-0 z-20 mt-2 w-72 space-y-4 rounded-md border border-hud-border bg-hud-panel p-4 shadow-lg">
        <RadioGroup
          legend="Motion"
          name="motion"
          options={MOTION_OPTIONS}
          labels={MOTION_LABELS}
          value={preferences.motion}
          onChange={(next) => setPreference("motion", next)}
        />
        <label className="flex items-center gap-2 text-sm">
          <input
            type="checkbox"
            checked={preferences.contrast === CONTRAST_OPTIONS[1]}
            onChange={(event) =>
              setPreference("contrast", event.target.checked ? CONTRAST_OPTIONS[1] : CONTRAST_OPTIONS[0])
            }
          />
          High contrast
        </label>
        <RadioGroup
          legend="Text size"
          name="text-size"
          options={TEXT_SCALES}
          labels={SCALE_LABELS}
          value={preferences.textScale}
          onChange={(next) => setPreference("textScale", next)}
        />
      </div>
    </details>
  );
}
