/* Lasian Eriste — Dedicated Home Assistant Lovelace Card (v0.5.0) */
/* Zero external dependencies, pure ES module + Shadow DOM. */

const CARD_VERSION = "0.5.0";
const CARD_TAG = "lasian-eriste-card";
const EDITOR_TAG = "lasian-eriste-card-editor";
const DEFAULT_PREFIX = "lasian_eriste_192_168_1_101";
const FAN_OPTIONS = ["V0", "V1", "V2", "V3", "V4", "V5", "V6", "Auto"];
const FLUE_MIN = 60;
const FLUE_MAX = 220;
const FLUE_THRESHOLDS = [
  { temp: 125, label: "V2" },
  { temp: 145, label: "V3" },
  { temp: 160, label: "V4" },
  { temp: 175, label: "V5" },
  { temp: 190, label: "V6" },
];
const SLOTS = [
  { key: "matin", label: "Matin" },
  { key: "soir", label: "Soir" },
  { key: "nuit", label: "Nuit" },
];

const FLAME_SVG = `
<svg viewBox="0 0 36 36" width="28" height="28" aria-hidden="true">
  <path class="flame-outer" d="M18 3c0 5-4 7.5-6.5 11.5C9.2 18.2 8 21.4 8 24c0 5.5 4.5 9 10 9s10-3.5 10-9c0-4.2-2.6-8.4-5.2-11.2-.2 2.2-1.1 3.7-2.4 4.7C21.2 13.6 20.5 7.5 18 3z"/>
  <path class="flame-inner" d="M18.2 16c-.1 2.4-1.4 3.8-2.6 5.3-1.1 1.4-1.6 2.6-1.6 4.1 0 2.6 1.8 4.6 4.1 4.6 2.4 0 4.2-2 4.2-4.6 0-2.5-1.5-5.3-4.1-9.4z"/>
</svg>`;

const REFRESH_SVG = `
<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
  <path d="M21 12a9 9 0 1 1-2.64-6.36"/>
  <polyline points="21 3 21 9 15 9"/>
</svg>`;

const CHEVRON_SVG = `
<svg viewBox="0 0 24 24" width="18" height="18" fill="none" stroke="currentColor" stroke-width="2" stroke-linecap="round" stroke-linejoin="round" aria-hidden="true">
  <polyline points="6 9 12 15 18 9"/>
</svg>`;

const CARD_STYLES = `
:host {
  display: block;
  --le-bg: var(--ha-card-background, var(--card-background-color, #1c1c1e));
  --le-surface: color-mix(in srgb, var(--primary-text-color, #111) 5%, transparent);
  --le-surface-hover: color-mix(in srgb, var(--primary-text-color, #111) 10%, transparent);
  --le-border: color-mix(in srgb, var(--divider-color, #888) 45%, transparent);
  --le-text: var(--primary-text-color, #1c1c1e);
  --le-muted: var(--secondary-text-color, #6b7280);
  --le-amber: #f59e0b;
  --le-orange: #ea580c;
  --le-red: #ef4444;
  --le-green: #10b981;
  --le-blue: #3b82f6;
  --le-slate: #94a3b8;
  --le-accent: var(--primary-color, #3b82f6);
  --le-radius: 14px;
}

ha-card {
  width: 100%;
  background: var(--le-bg);
  color: var(--le-text);
  border-radius: var(--ha-card-border-radius, 18px);
  padding: 16px;
  font-family: var(--paper-font-body1_-_font-family, inherit);
  box-sizing: border-box;
  overflow: hidden;
}

.le-root {
  display: flex;
  flex-direction: column;
  gap: 14px;
  min-width: 0;
  box-sizing: border-box;
}

/* Header */
.le-header {
  display: flex;
  align-items: center;
  gap: 12px;
}

.le-emblem {
  width: 46px;
  height: 46px;
  border-radius: 14px;
  display: flex;
  align-items: center;
  justify-content: center;
  background: var(--le-surface);
  border: 1px solid var(--le-border);
  flex-shrink: 0;
  transition: background 0.3s ease, border-color 0.3s ease, box-shadow 0.3s ease;
}

.le-emblem .flame-outer {
  fill: var(--le-slate);
  transition: fill 0.3s ease;
}

.le-emblem .flame-inner {
  fill: color-mix(in srgb, var(--le-slate) 45%, #fff);
  transition: fill 0.3s ease;
}

.le-emblem.mode-heat {
  background: color-mix(in srgb, var(--le-orange) 16%, transparent);
  border-color: color-mix(in srgb, var(--le-amber) 45%, transparent);
  box-shadow: 0 0 18px color-mix(in srgb, var(--le-amber) 24%, transparent);
}

.le-emblem.mode-heat .flame-outer {
  fill: var(--le-orange);
  transform-origin: 18px 28px;
  animation: le-flicker 1.9s ease-in-out infinite;
}

.le-emblem.mode-heat .flame-inner {
  fill: #fde047;
  transform-origin: 18px 28px;
  animation: le-flicker 1.4s ease-in-out infinite reverse;
}

.le-emblem.mode-cool {
  background: color-mix(in srgb, var(--le-amber) 12%, transparent);
  border-color: color-mix(in srgb, var(--le-amber) 30%, transparent);
}

.le-emblem.mode-cool .flame-outer {
  fill: #d97706;
  opacity: 0.78;
}

.le-emblem.mode-cool .flame-inner {
  fill: #fbbf24;
  opacity: 0.65;
}

.le-emblem.mode-error {
  background: color-mix(in srgb, var(--le-red) 18%, transparent);
  border-color: color-mix(in srgb, var(--le-red) 55%, transparent);
}

.le-emblem.mode-error .flame-outer {
  fill: var(--le-red);
}

.le-emblem.mode-error .flame-inner {
  fill: #fecaca;
}

@keyframes le-flicker {
  0%, 100% { transform: scale(1, 1) rotate(0deg); }
  25% { transform: scale(1.03, 0.96) rotate(-1.5deg); }
  50% { transform: scale(0.97, 1.05) rotate(1deg); }
  75% { transform: scale(1.02, 0.98) rotate(-0.8deg); }
}

.le-header-info {
  flex: 1;
  min-width: 0;
}

.le-title-row {
  display: flex;
  align-items: center;
  gap: 8px;
  flex-wrap: wrap;
}

.le-title {
  font-size: 1.08rem;
  font-weight: 700;
  letter-spacing: -0.01em;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.le-badge {
  font-size: 0.72rem;
  font-weight: 600;
  padding: 2px 9px;
  border-radius: 999px;
  background: var(--le-surface);
  color: var(--le-muted);
  border: 1px solid var(--le-border);
  white-space: nowrap;
}

.le-badge.mode-heat {
  color: #fff;
  background: linear-gradient(135deg, var(--le-amber), var(--le-orange));
  border-color: transparent;
}

.le-badge.mode-cool {
  color: var(--le-amber);
  background: color-mix(in srgb, var(--le-amber) 14%, transparent);
  border-color: color-mix(in srgb, var(--le-amber) 35%, transparent);
}

.le-badge.mode-error {
  color: #fff;
  background: var(--le-red);
  border-color: transparent;
}

.le-subtitle {
  margin-top: 3px;
  font-size: 0.78rem;
  color: var(--le-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.le-icon-btn {
  width: 36px;
  height: 36px;
  border-radius: 50%;
  border: 1px solid var(--le-border);
  background: var(--le-surface);
  color: var(--le-text);
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
  transition: background 0.15s ease, transform 0.15s ease;
}

.le-icon-btn:hover {
  background: var(--le-surface-hover);
}

.le-icon-btn:active {
  transform: scale(0.94);
}

.le-icon-btn.spinning svg {
  animation: le-spin 0.8s linear infinite;
}

@keyframes le-spin {
  to { transform: rotate(360deg); }
}

/* Temperature pair */
.le-temps {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 10px;
  min-width: 0;
  box-sizing: border-box;
}

.le-temp-box {
  background: var(--le-surface);
  border: 1px solid var(--le-border);
  border-radius: var(--le-radius);
  padding: 12px;
  display: flex;
  flex-direction: column;
  justify-content: space-between;
  min-width: 0;
}

.le-label {
  font-size: 0.72rem;
  font-weight: 600;
  text-transform: uppercase;
  letter-spacing: 0.05em;
  color: var(--le-muted);
}

.le-temp-value {
  margin-top: 4px;
  font-size: 1.65rem;
  font-weight: 700;
  line-height: 1.1;
  font-variant-numeric: tabular-nums;
}

.le-temp-ext {
  margin-top: 4px;
  font-size: 0.74rem;
  color: var(--le-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.le-temp-ext.hidden {
  display: none;
}

.le-stepper {
  margin-top: 6px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 6px;
}

.le-step-val {
  font-size: 1.38rem;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
  text-align: center;
  flex: 1;
  white-space: nowrap;
}

.le-step-val.pending {
  opacity: 0.55;
}

.le-step-btn {
  width: 32px;
  height: 32px;
  border-radius: 10px;
  border: 1px solid var(--le-border);
  background: var(--le-bg);
  color: var(--le-text);
  font-size: 1.15rem;
  font-weight: 600;
  line-height: 1;
  display: flex;
  align-items: center;
  justify-content: center;
  cursor: pointer;
  flex-shrink: 0;
  transition: background 0.15s ease, transform 0.12s ease;
}

.le-step-btn:hover {
  background: var(--le-surface-hover);
}

.le-step-btn:active {
  transform: scale(0.92);
}

.le-step-btn:disabled {
  opacity: 0.45;
  cursor: default;
}

/* Flue section */
.le-flue-box {
  background: var(--le-surface);
  border: 1px solid var(--le-border);
  border-radius: var(--le-radius);
  padding: 12px;
}

.le-flue-top {
  display: flex;
  align-items: baseline;
  justify-content: space-between;
  gap: 8px;
}

.le-flue-reading {
  display: flex;
  align-items: baseline;
  gap: 8px;
}

.le-flue-val {
  font-size: 1.3rem;
  font-weight: 700;
  font-variant-numeric: tabular-nums;
}

.le-flue-meta {
  display: flex;
  align-items: center;
  gap: 6px;
  font-size: 0.72rem;
  color: var(--le-muted);
  flex-wrap: wrap;
  justify-content: flex-end;
}

.le-poll-chip {
  padding: 2px 7px;
  border-radius: 999px;
  border: 1px solid var(--le-border);
  background: var(--le-bg);
  font-variant-numeric: tabular-nums;
}

.le-bar-wrap {
  margin-top: 12px;
}

.le-bar-track {
  position: relative;
  height: 12px;
  border-radius: 999px;
  background: linear-gradient(
    90deg,
    #3b82f6 0%,
    #3b82f6 40.6%,
    #10b981 40.6%,
    #10b981 65.6%,
    #f59e0b 65.6%,
    #f59e0b 81.25%,
    #ef4444 81.25%,
    #ef4444 100%
  );
  overflow: visible;
}

.le-tick {
  position: absolute;
  top: -2px;
  bottom: -2px;
  width: 1.5px;
  background: rgba(255, 255, 255, 0.75);
  transform: translateX(-50%);
  pointer-events: none;
}

.le-cursor {
  position: absolute;
  top: 50%;
  width: 14px;
  height: 18px;
  border-radius: 5px;
  background: #fff;
  border: 2px solid #111827;
  box-shadow: 0 1px 5px rgba(0, 0, 0, 0.45);
  transform: translate(-50%, -50%);
  transition: left 0.45s cubic-bezier(0.22, 1, 0.36, 1), opacity 0.25s ease;
  pointer-events: none;
}

.le-cursor.hidden {
  opacity: 0;
}

.le-bar-labels {
  position: relative;
  height: 15px;
  margin-top: 5px;
  font-size: 0.65rem;
  color: var(--le-muted);
  font-variant-numeric: tabular-nums;
}

.le-bar-labels span {
  position: absolute;
  transform: translateX(-50%);
  white-space: nowrap;
}

.le-bar-labels span.edge-left {
  left: 0;
  transform: none;
}

.le-bar-labels span.edge-right {
  right: 0;
  transform: none;
}

.le-auto-status {
  margin-top: 6px;
  font-size: 0.73rem;
  color: var(--le-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

/* Fan buttons */
.le-fan-section {
  display: flex;
  flex-direction: column;
  gap: 7px;
}

.le-fan-head {
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
}

.le-fan-mode {
  font-size: 0.7rem;
  font-weight: 600;
  color: var(--le-muted);
  padding: 2px 8px;
  border-radius: 999px;
  border: 1px solid var(--le-border);
  background: var(--le-surface);
  white-space: nowrap;
}

.le-fan-mode.auto {
  color: var(--le-amber);
  background: color-mix(in srgb, var(--le-amber) 14%, transparent);
  border-color: color-mix(in srgb, var(--le-amber) 42%, transparent);
}

.le-fan-row {
  display: grid;
  grid-template-columns: repeat(8, minmax(0, 1fr));
  gap: 5px;
  min-width: 0;
  box-sizing: border-box;
}

.le-fan-btn {
  min-width: 0;
  box-sizing: border-box;
  border: 1px solid var(--le-border);
  background: var(--le-surface);
  color: var(--le-text);
  border-radius: 10px;
  padding: 8px 2px;
  font-size: 0.78rem;
  font-weight: 600;
  cursor: pointer;
  transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease, transform 0.1s ease, opacity 0.15s ease;
}

.le-fan-btn:hover:not(:disabled) {
  background: var(--le-surface-hover);
}

.le-fan-btn:active:not(:disabled) {
  transform: scale(0.94);
}

.le-fan-btn.active {
  background: var(--le-accent);
  color: #fff;
  border-color: transparent;
  box-shadow: 0 2px 8px color-mix(in srgb, var(--le-accent) 35%, transparent);
}

.le-fan-row.locked .le-fan-btn {
  cursor: not-allowed;
  opacity: 0.42;
}

.le-fan-row.locked .le-fan-btn.active {
  opacity: 1;
  background: linear-gradient(135deg, var(--le-amber), var(--le-orange));
  box-shadow: 0 2px 8px color-mix(in srgb, var(--le-amber) 35%, transparent);
}

.le-fan-btn.pending {
  opacity: 0.6;
}

/* Mode pills */
.le-pills {
  display: grid;
  grid-template-columns: repeat(2, minmax(0, 1fr));
  gap: 6px;
  min-width: 0;
  box-sizing: border-box;
}

.le-pill {
  min-width: 0;
  box-sizing: border-box;
  display: flex;
  align-items: center;
  justify-content: center;
  gap: 6px;
  padding: 8px 6px;
  border-radius: 999px;
  border: 1px solid var(--le-border);
  background: var(--le-surface);
  color: var(--le-muted);
  font-size: 0.75rem;
  font-weight: 600;
  cursor: pointer;
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
  transition: background 0.15s ease, color 0.15s ease, border-color 0.15s ease;
}

.le-pill > span:last-child {
  overflow: hidden;
  text-overflow: ellipsis;
  min-width: 0;
}

.le-pill:hover {
  background: var(--le-surface-hover);
}

.le-pill-dot {
  width: 7px;
  height: 7px;
  border-radius: 50%;
  background: var(--le-slate);
  flex-shrink: 0;
}

.le-pill.active {
  color: var(--le-text);
  background: color-mix(in srgb, var(--le-green) 16%, transparent);
  border-color: color-mix(in srgb, var(--le-green) 48%, transparent);
}

.le-pill.active .le-pill-dot {
  background: var(--le-green);
}

.le-pill.pill-auto.active {
  background: color-mix(in srgb, var(--le-amber) 18%, transparent);
  border-color: color-mix(in srgb, var(--le-amber) 50%, transparent);
}

.le-pill.pill-auto.active .le-pill-dot {
  background: var(--le-amber);
}

.le-pill.pill-standby.active {
  background: color-mix(in srgb, var(--le-blue) 18%, transparent);
  border-color: color-mix(in srgb, var(--le-blue) 50%, transparent);
}

.le-pill.pill-standby.active .le-pill-dot {
  background: var(--le-blue);
}

/* Schedule drawer */
.le-sched {
  border-top: 1px solid var(--le-border);
  padding-top: 10px;
}

.le-sched-toggle {
  width: 100%;
  background: none;
  border: none;
  color: var(--le-text);
  padding: 4px 2px;
  display: flex;
  align-items: center;
  justify-content: space-between;
  gap: 8px;
  cursor: pointer;
  text-align: left;
}

.le-sched-toggle-text {
  display: flex;
  flex-direction: column;
  min-width: 0;
}

.le-sched-summary {
  margin-top: 2px;
  font-size: 0.74rem;
  color: var(--le-muted);
  white-space: nowrap;
  overflow: hidden;
  text-overflow: ellipsis;
}

.le-sched-chev {
  color: var(--le-muted);
  display: flex;
  transition: transform 0.2s ease;
  flex-shrink: 0;
}

.le-sched.open .le-sched-chev {
  transform: rotate(180deg);
}

.le-sched-body {
  display: none;
  flex-direction: column;
  gap: 8px;
  margin-top: 10px;
}

.le-sched.open .le-sched-body {
  display: flex;
}

.le-sched-row {
  display: grid;
  grid-template-columns: 56px 1fr auto;
  align-items: center;
  gap: 8px;
  background: var(--le-surface);
  border: 1px solid var(--le-border);
  border-radius: 11px;
  padding: 7px 9px;
}

.le-sched-name {
  font-size: 0.82rem;
  font-weight: 600;
}

.le-time-input {
  background: var(--le-bg);
  color: var(--le-text);
  border: 1px solid var(--le-border);
  border-radius: 8px;
  padding: 4px 7px;
  font-size: 0.82rem;
  font-family: inherit;
  width: fit-content;
  color-scheme: light dark;
}

.le-slot-stepper {
  display: flex;
  align-items: center;
  gap: 5px;
}

.le-slot-stepper .le-step-btn {
  width: 28px;
  height: 28px;
  border-radius: 8px;
  font-size: 1rem;
}

.le-slot-val {
  min-width: 48px;
  text-align: center;
  font-size: 0.84rem;
  font-weight: 600;
  font-variant-numeric: tabular-nums;
}

.le-missing {
  font-size: 0.78rem;
  color: var(--le-muted);
  text-align: center;
  padding: 8px 4px;
}

@media (max-width: 360px) {
  .le-fan-btn {
    font-size: 0.71rem;
    padding: 7px 1px;
  }
  .le-pill {
    font-size: 0.7rem;
    padding: 7px 4px;
  }
}
`;

function clamp(num, min, max) {
  return Math.min(max, Math.max(min, num));
}

function isAvailable(stateObj) {
  return (
    stateObj &&
    stateObj.state !== undefined &&
    stateObj.state !== "unknown" &&
    stateObj.state !== "unavailable"
  );
}

function formatTemp(value, decimals = 1) {
  if (value === null || value === undefined || Number.isNaN(value)) return "—";
  return `${value.toFixed(decimals).replace(".", ",")} °C`;
}

function parseNumericState(stateObj) {
  if (!isAvailable(stateObj)) return null;
  const val = parseFloat(stateObj.state);
  return Number.isNaN(val) ? null : val;
}

function normalizeText(value) {
  return String(value || "")
    .normalize("NFD")
    .replace(/[\u0300-\u036f]/g, "")
    .toLowerCase();
}

function entityLabel(eid, stateObj) {
  const friendly =
    stateObj && stateObj.attributes && stateObj.attributes.friendly_name
      ? stateObj.attributes.friendly_name
      : "";
  return `${normalizeText(eid)} ${normalizeText(friendly)}`;
}

function detectPrefixFromHass(hass) {
  if (!hass || !hass.states) return "";
  const match = Object.keys(hass.states).find((eid) => {
    if (!eid.startsWith("sensor.")) return false;
    const attrs = hass.states[eid]?.attributes || {};
    if (attrs.state_code !== undefined && attrs.raw_hex !== undefined) return true;
    return eid.startsWith("sensor.lasian_eriste_") && eid.endsWith("_etat_du_poele");
  });
  if (match) {
    const suffix = "_etat_du_poele";
    if (match.endsWith(suffix)) {
      return match.slice("sensor.".length, -suffix.length);
    }
  }
  return "";
}

function stateMode(stateLabel) {
  const s = (stateLabel || "").toLowerCase();
  if (
    s.includes("marche") ||
    s.includes("modulation") ||
    s.includes("allumage") ||
    s.includes("stabilisation") ||
    s.includes("chauffe")
  ) {
    return "heat";
  }
  if (s.includes("extinction") || s.includes("contrôle") || s.includes("controle")) {
    return "cool";
  }
  if (s.includes("défaut") || s.includes("defaut") || s.includes("sécurité") || s.includes("securite")) {
    return "error";
  }
  return "idle";
}

function formatAutoStatus(raw) {
  if (!raw || raw === "idle") return "En attente de mesure";
  if (raw === "disabled") return "Désactivé — contrôle manuel prioritaire";
  if (raw === "armed") return "Armé — évaluation imminente…";
  if (raw.startsWith("applied:")) return `Réglé : ${raw.slice("applied:".length).trim()}`;
  if (raw.startsWith("apply:")) return `Ajustement : ${raw.slice("apply:".length).trim()}`;
  if (raw.startsWith("unchanged:")) return `Maintenu (${raw.slice("unchanged:".length).trim()})`;
  if (raw.startsWith("cooldown:")) return `Temporisation : ${raw.slice("cooldown:".length).trim()}`;
  if (raw.startsWith("skip_inactive_state:")) return "En pause hors chauffe";
  if (raw.startsWith("error:")) return `Erreur : ${raw.slice("error:".length).trim()}`;
  return raw;
}

class LasianEristeCard extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._built = false;
    this._scheduleOpen = false;
    this._pendingSetpoint = null;
    this._pendingSetpointTimer = null;
    this._pendingFan = null;
    this._pendingFanTimer = null;
    this._refreshing = false;
    this._els = {};
  }

  static getConfigElement() {
    return document.createElement(EDITOR_TAG);
  }

  static getStubConfig(hass) {
    return {
      title: "Lasian Eriste",
      prefix: detectPrefixFromHass(hass),
      show_schedule: false,
    };
  }

  setConfig(config) {
    const prefix = config && config.prefix ? String(config.prefix).trim() : "";
    this._config = {
      title: config && config.title ? String(config.title) : "Lasian Eriste",
      prefix,
      external_temp_entity:
        config && config.external_temp_entity ? String(config.external_temp_entity).trim() : "",
      show_schedule: Boolean(config && config.show_schedule),
    };
    this._scheduleOpen = this._config.show_schedule;
    if (!this._built) {
      this._buildDom();
    }
    this._updateScheduleOpenClass();
    this._render();
  }

  set hass(hass) {
    this._hass = hass;
    if (!this._built) {
      this._buildDom();
    }
    this._render();
  }

  getCardSize() {
    return this._scheduleOpen ? 7 : 5;
  }

  getGridOptions() {
    return {
      columns: 12,
      min_columns: 12,
      rows: "auto",
      min_rows: 5,
    };
  }

  _buildPrefixMap(p) {
    return {
      state: `sensor.${p}_etat_du_poele`,
      ambient: `sensor.${p}_temperature_ambiante`,
      flue: `sensor.${p}_temperature_fumees`,
      setpoint: `sensor.${p}_derniere_consigne_appliquee`,
      next: `sensor.${p}_prochain_creneau`,
      fan: `select.${p}_ventilation`,
      standby: `switch.${p}_stand_by`,
      fanAuto: `switch.${p}_asservissement_ventilation`,
      polling: `switch.${p}_suivi_temps_reel`,
      schedule: `switch.${p}_programmation_active`,
      refresh: `button.${p}_lire_le_poele_maintenant`,
      slots: SLOTS.map((s) => ({
        key: s.key,
        label: s.label,
        time: `time.${p}_heure_${s.key}`,
        temp: `number.${p}_consigne_${s.key}`,
      })),
    };
  }

  _entityIds() {
    const states = (this._hass && this._hass.states) || {};
    const cfgPrefix = (this._config.prefix || "").trim();

    // Honor explicit prefix when it resolves to an actual entity in hass.states.
    if (cfgPrefix) {
      const explicit = this._buildPrefixMap(cfgPrefix);
      if (states[explicit.state] || states[explicit.flue] || states[explicit.fan]) {
        return explicit;
      }
    }

    // Pass 1: locate the stove device_id via hass.devices or the status sensor anchor,
    // then gather all entity IDs linked to that device_id in hass.entities.
    // Note: EntityRegistryDisplayEntry in hass.entities does NOT expose `.platform`.
    let pool = [];
    let trustedDevicePool = false;
    const allKeys = Object.keys(states);
    const registry = this._hass && this._hass.entities;
    const devices = this._hass && this._hass.devices;

    const anchorSensor = allKeys.find((eid) => {
      if (!eid.startsWith("sensor.")) return false;
      const attrs = states[eid]?.attributes || {};
      return attrs.state_code !== undefined && attrs.raw_hex !== undefined;
    });

    if (registry && typeof registry === "object") {
      let targetDeviceId = null;

      if (anchorSensor && registry[anchorSensor]?.device_id) {
        targetDeviceId = registry[anchorSensor].device_id;
      }

      if (!targetDeviceId && devices && typeof devices === "object") {
        const devEntries = Object.entries(devices);
        const matchedDev = devEntries.find(([, dev]) => {
          if (!dev) return false;
          const mfg = normalizeText(dev.manufacturer);
          const model = normalizeText(dev.model);
          const name = normalizeText(dev.name_by_user || dev.name);
          if (cfgPrefix && !name.includes(normalizeText(cfgPrefix))) {
            return false;
          }
          return mfg.includes("lasian") || model === "eriste" || name.includes("lasian");
        });
        if (matchedDev) {
          targetDeviceId = matchedDev[0];
        }
      }

      if (targetDeviceId) {
        pool = Object.entries(registry)
          .filter(([eid, entry]) => entry && entry.device_id === targetDeviceId && eid in states)
          .map(([eid]) => eid);
        if (pool.length > 0) {
          trustedDevicePool = true;
        }
      }
    }

    // Pass 2: fallback via unique attribute signatures in hass.states.
    if (pool.length === 0) {
      const anchorPrefix =
        anchorSensor && anchorSensor.includes("_etat")
          ? anchorSensor.slice("sensor.".length, anchorSensor.lastIndexOf("_etat"))
          : "";
      pool = allKeys.filter((eid) => {
        const norm = normalizeText(eid);
        return (
          eid === anchorSensor ||
          (anchorPrefix && norm.includes(anchorPrefix)) ||
          norm.includes("lasian")
        );
      });
    }

    const byDomain = (domain) => pool.filter((eid) => eid.startsWith(`${domain}.`));
    const sensors = byDomain("sensor");
    const selects = byDomain("select");
    const buttons = byDomain("button");
    const switches = byDomain("switch");
    const times = byDomain("time");
    const numbers = byDomain("number");

    const findMatch = (list, pred) => list.find((eid) => pred(eid, states[eid])) || "";

    const stateEid =
      findMatch(sensors, (_eid, st) => {
        const attrs = st?.attributes || {};
        return attrs.state_code !== undefined && attrs.raw_hex !== undefined;
      }) ||
      findMatch(sensors, (eid, st) => {
        const lbl = entityLabel(eid, st);
        return lbl.includes("etat du poele") || lbl.includes("etat_du_poele");
      });

    const flueEid =
      findMatch(sensors, (_eid, st) => {
        const attrs = st?.attributes || {};
        return attrs.fan_auto_enabled !== undefined || attrs.poll_interval_s !== undefined;
      }) || findMatch(sensors, (eid, st) => entityLabel(eid, st).includes("fumees"));

    const setpointEid =
      findMatch(sensors, (_eid, st) => {
        const attrs = st?.attributes || {};
        return attrs.schedule_enabled !== undefined && attrs.last_status !== undefined;
      }) ||
      findMatch(sensors, (eid, st) => {
        const lbl = entityLabel(eid, st);
        return lbl.includes("derniere consigne") || lbl.includes("derniere_consigne");
      });

    const nextEid =
      findMatch(sensors, (_eid, st) => {
        const attrs = st?.attributes || {};
        return attrs.next_at !== undefined || attrs.slot_key !== undefined;
      }) ||
      findMatch(sensors, (eid, st) => {
        const lbl = entityLabel(eid, st);
        return (
          lbl.includes("prochain creneau") ||
          lbl.includes("prochain_creneau") ||
          (typeof st?.state === "string" && st.state.includes("→"))
        );
      });

    const ambientEid =
      findMatch(sensors, (eid, st) => {
        if (eid === flueEid || eid === setpointEid || eid === stateEid || eid === nextEid) {
          return false;
        }
        return st?.attributes?.device_class === "temperature";
      }) ||
      findMatch(sensors, (eid, st) => entityLabel(eid, st).includes("ambiante"));

    const fanEid =
      (trustedDevicePool && selects.length === 1 ? selects[0] : "") ||
      findMatch(selects, (eid, st) => entityLabel(eid, st).includes("ventilation")) ||
      selects[0] ||
      "";

    const refreshEid =
      (trustedDevicePool && buttons.length === 1 ? buttons[0] : "") ||
      findMatch(buttons, (eid, st) => entityLabel(eid, st).includes("lire")) ||
      buttons[0] ||
      "";

    const standbyEid = findMatch(switches, (eid, st) => {
      const lbl = entityLabel(eid, st);
      return (
        lbl.includes("stand_by") ||
        lbl.includes("stand-by") ||
        lbl.includes("standby")
      );
    });
    const fanAutoEid = findMatch(switches, (eid, st) => {
      const lbl = entityLabel(eid, st);
      return lbl.includes("asservissement") || lbl.includes("fan_auto");
    });
    const pollingEid = findMatch(switches, (eid, st) => {
      const lbl = entityLabel(eid, st);
      return lbl.includes("suivi") || lbl.includes("polling");
    });
    const scheduleEid = findMatch(switches, (eid, st) => {
      const lbl = entityLabel(eid, st);
      return lbl.includes("programmation") || lbl.includes("schedule");
    });

    const slotAliases = {
      matin: ["matin", "morning"],
      soir: ["soir", "evening"],
      nuit: ["nuit", "night"],
    };
    const resolvedSlots = SLOTS.map((s) => {
      const aliases = slotAliases[s.key] || [s.key];
      const matchSlot = (list) =>
        findMatch(list, (eid, st) => {
          const lbl = entityLabel(eid, st);
          return aliases.some((a) => lbl.includes(a));
        });
      return {
        key: s.key,
        label: s.label,
        time: matchSlot(times),
        temp: matchSlot(numbers),
      };
    });

    const fallback = this._buildPrefixMap(cfgPrefix || DEFAULT_PREFIX);
    return {
      state: stateEid || fallback.state,
      ambient: ambientEid || fallback.ambient,
      flue: flueEid || fallback.flue,
      setpoint: setpointEid || fallback.setpoint,
      next: nextEid || fallback.next,
      fan: fanEid || fallback.fan,
      standby: standbyEid || fallback.standby,
      fanAuto: fanAutoEid || fallback.fanAuto,
      polling: pollingEid || fallback.polling,
      schedule: scheduleEid || fallback.schedule,
      refresh: refreshEid || fallback.refresh,
      slots: resolvedSlots.map((s, idx) => ({
        key: s.key,
        label: s.label,
        time: s.time || fallback.slots[idx].time,
        temp: s.temp || fallback.slots[idx].temp,
      })),
    };
  }

  _buildDom() {
    const tickHtml = FLUE_THRESHOLDS.map((t) => {
      const pct = clamp(((t.temp - FLUE_MIN) / (FLUE_MAX - FLUE_MIN)) * 100, 0, 100);
      return `<div class="le-tick" style="left:${pct.toFixed(2)}%"></div>`;
    }).join("");

    const labelHtml = [
      `<span class="edge-left">${FLUE_MIN}°</span>`,
      ...FLUE_THRESHOLDS.map((t) => {
        const pct = clamp(((t.temp - FLUE_MIN) / (FLUE_MAX - FLUE_MIN)) * 100, 0, 100);
        return `<span style="left:${pct.toFixed(2)}%">${t.label}</span>`;
      }),
      `<span class="edge-right">${FLUE_MAX}°</span>`,
    ].join("");

    const fanButtonsHtml = FAN_OPTIONS.map(
      (opt) =>
        `<button type="button" class="le-fan-btn" data-fan="${opt}">${opt}</button>`
    ).join("");

    const slotsHtml = SLOTS.map(
      (s) => `
      <div class="le-sched-row" data-slot="${s.key}">
        <div class="le-sched-name">${s.label}</div>
        <input type="time" class="le-time-input" data-slot-time="${s.key}" aria-label="Heure ${s.label}">
        <div class="le-slot-stepper">
          <button type="button" class="le-step-btn" data-slot-delta="-0.5" data-slot-key="${s.key}" aria-label="Diminuer ${s.label}">−</button>
          <span class="le-slot-val" data-slot-val="${s.key}">—</span>
          <button type="button" class="le-step-btn" data-slot-delta="0.5" data-slot-key="${s.key}" aria-label="Augmenter ${s.label}">+</button>
        </div>
      </div>`
    ).join("");

    this.shadowRoot.innerHTML = `
      <style>${CARD_STYLES}</style>
      <ha-card data-version="${CARD_VERSION}">
        <div class="le-root">
          <div class="le-header">
            <div class="le-emblem" id="emblem">${FLAME_SVG}</div>
            <div class="le-header-info">
              <div class="le-title-row">
                <div class="le-title" id="title">Lasian Eriste</div>
                <span class="le-badge" id="state-badge">—</span>
              </div>
              <div class="le-subtitle" id="subtitle">Prochain créneau : —</div>
            </div>
            <button type="button" class="le-icon-btn" id="refresh-btn" title="Lire le poêle maintenant" aria-label="Lire le poêle maintenant">
              ${REFRESH_SVG}
            </button>
          </div>

          <div class="le-temps">
            <div class="le-temp-box">
              <span class="le-label">Ambiante</span>
              <div class="le-temp-value" id="ambient-val">—</div>
              <div class="le-temp-ext hidden" id="ext-val"></div>
            </div>
            <div class="le-temp-box">
              <span class="le-label">Consigne</span>
              <div class="le-stepper">
                <button type="button" class="le-step-btn" id="sp-minus" aria-label="Diminuer la consigne">−</button>
                <span class="le-step-val" id="sp-val">—</span>
                <button type="button" class="le-step-btn" id="sp-plus" aria-label="Augmenter la consigne">+</button>
              </div>
            </div>
          </div>

          <div class="le-flue-box">
            <div class="le-flue-top">
              <div class="le-flue-reading">
                <span class="le-label">Fumées</span>
                <span class="le-flue-val" id="flue-val">—</span>
              </div>
              <div class="le-flue-meta">
                <span class="le-poll-chip" id="poll-chip">Suivi : —</span>
              </div>
            </div>
            <div class="le-bar-wrap">
              <div class="le-bar-track">
                ${tickHtml}
                <div class="le-cursor hidden" id="flue-cursor"></div>
              </div>
              <div class="le-bar-labels">${labelHtml}</div>
            </div>
            <div class="le-auto-status" id="auto-status">Asservissement : —</div>
          </div>

          <div class="le-fan-section">
            <div class="le-fan-head">
              <span class="le-label">Ventilation interne</span>
              <span class="le-fan-mode" id="fan-mode">Manuel</span>
            </div>
            <div class="le-fan-row" id="fan-row">${fanButtonsHtml}</div>
          </div>

          <div class="le-pills">
            <button type="button" class="le-pill pill-standby" id="pill-standby">
              <span class="le-pill-dot"></span><span>Stand-by</span>
            </button>
            <button type="button" class="le-pill pill-auto" id="pill-auto">
              <span class="le-pill-dot"></span><span>Asservissement</span>
            </button>
            <button type="button" class="le-pill" id="pill-polling">
              <span class="le-pill-dot"></span><span>Suivi</span>
            </button>
            <button type="button" class="le-pill" id="pill-schedule">
              <span class="le-pill-dot"></span><span>Planning</span>
            </button>
          </div>

          <div class="le-sched" id="sched">
            <button type="button" class="le-sched-toggle" id="sched-toggle" aria-expanded="false">
              <span class="le-sched-toggle-text">
                <span class="le-label">Programmation horaire</span>
                <span class="le-sched-summary" id="sched-summary">—</span>
              </span>
              <span class="le-sched-chev">${CHEVRON_SVG}</span>
            </button>
            <div class="le-sched-body">${slotsHtml}</div>
          </div>
        </div>
      </ha-card>
    `;

    const q = (sel) => this.shadowRoot.querySelector(sel);
    this._els = {
      emblem: q("#emblem"),
      title: q("#title"),
      stateBadge: q("#state-badge"),
      subtitle: q("#subtitle"),
      refreshBtn: q("#refresh-btn"),
      ambientVal: q("#ambient-val"),
      extVal: q("#ext-val"),
      spMinus: q("#sp-minus"),
      spPlus: q("#sp-plus"),
      spVal: q("#sp-val"),
      flueVal: q("#flue-val"),
      pollChip: q("#poll-chip"),
      flueCursor: q("#flue-cursor"),
      autoStatus: q("#auto-status"),
      fanMode: q("#fan-mode"),
      fanRow: q("#fan-row"),
      fanButtons: Array.from(this.shadowRoot.querySelectorAll(".le-fan-btn")),
      pillStandby: q("#pill-standby"),
      pillAuto: q("#pill-auto"),
      pillPolling: q("#pill-polling"),
      pillSchedule: q("#pill-schedule"),
      sched: q("#sched"),
      schedToggle: q("#sched-toggle"),
      schedSummary: q("#sched-summary"),
      slotTimes: {},
      slotVals: {},
    };

    SLOTS.forEach((s) => {
      this._els.slotTimes[s.key] = q(`[data-slot-time="${s.key}"]`);
      this._els.slotVals[s.key] = q(`[data-slot-val="${s.key}"]`);
    });

    this._els.refreshBtn.addEventListener("click", () => this._handleRefresh());
    this._els.spMinus.addEventListener("click", () => this._handleSetpointDelta(-0.5));
    this._els.spPlus.addEventListener("click", () => this._handleSetpointDelta(0.5));
    this._els.fanButtons.forEach((btn) => {
      btn.addEventListener("click", () => this._handleFanSelect(btn.dataset.fan));
    });
    this._els.pillStandby.addEventListener("click", () => this._toggleSwitch("standby"));
    this._els.pillAuto.addEventListener("click", () => this._toggleSwitch("fanAuto"));
    this._els.pillPolling.addEventListener("click", () => this._toggleSwitch("polling"));
    this._els.pillSchedule.addEventListener("click", () => this._toggleSwitch("schedule"));
    this._els.schedToggle.addEventListener("click", () => {
      this._scheduleOpen = !this._scheduleOpen;
      this._updateScheduleOpenClass();
    });

    SLOTS.forEach((s) => {
      const input = this._els.slotTimes[s.key];
      input.addEventListener("change", () => this._handleSlotTimeChange(s.key, input.value));
    });
    this.shadowRoot.querySelectorAll("[data-slot-delta]").forEach((btn) => {
      btn.addEventListener("click", () => {
        const key = btn.dataset.slotKey;
        const delta = parseFloat(btn.dataset.slotDelta);
        this._handleSlotTempDelta(key, delta);
      });
    });

    this._built = true;
  }

  _updateScheduleOpenClass() {
    if (!this._built) return;
    this._els.sched.classList.toggle("open", this._scheduleOpen);
    this._els.schedToggle.setAttribute("aria-expanded", String(this._scheduleOpen));
  }

  _handleRefresh() {
    if (!this._hass) return;
    const ids = this._entityIds();
    this._refreshing = true;
    this._els.refreshBtn.classList.add("spinning");
    Promise.resolve(
      this._hass.callService("button", "press", { entity_id: ids.refresh })
    ).finally(() => {
      setTimeout(() => {
        this._refreshing = false;
        this._els.refreshBtn.classList.remove("spinning");
      }, 900);
    });
  }

  _handleSetpointDelta(delta) {
    if (!this._hass) return;
    const ids = this._entityIds();
    const base =
      this._pendingSetpoint !== null
        ? this._pendingSetpoint
        : parseNumericState(this._hass.states[ids.setpoint]);
    if (base === null) return;
    const next = clamp(Math.round((base + delta) * 2) / 2, 10.0, 30.0);
    this._pendingSetpoint = next;
    this._render();

    if (this._pendingSetpointTimer) clearTimeout(this._pendingSetpointTimer);
    this._pendingSetpointTimer = setTimeout(() => {
      this._pendingSetpoint = null;
      this._pendingSetpointTimer = null;
      this._render();
    }, 3500);

    Promise.resolve(
      this._hass.callService("lasian_eriste", "set_temperature", { temperature: next })
    ).catch(() => {
      this._pendingSetpoint = null;
      this._render();
    });
  }

  _handleFanSelect(option) {
    if (!this._hass || !option) return;
    const ids = this._entityIds();
    if (this._hass.states[ids.fanAuto]?.state === "on") return;
    this._pendingFan = option;
    this._render();

    if (this._pendingFanTimer) clearTimeout(this._pendingFanTimer);
    this._pendingFanTimer = setTimeout(() => {
      this._pendingFan = null;
      this._pendingFanTimer = null;
      this._render();
    }, 3500);

    Promise.resolve(
      this._hass.callService("select", "select_option", {
        entity_id: ids.fan,
        option,
      })
    ).catch(() => {
      this._pendingFan = null;
      this._render();
    });
  }

  _toggleSwitch(kind) {
    if (!this._hass) return;
    const ids = this._entityIds();
    const entityId = ids[kind];
    if (!entityId) return;
    this._hass.callService("switch", "toggle", { entity_id: entityId });
  }

  _handleSlotTimeChange(slotKey, rawValue) {
    if (!this._hass || !rawValue) return;
    const ids = this._entityIds();
    const slot = ids.slots.find((s) => s.key === slotKey);
    if (!slot) return;
    const formatted = rawValue.length === 5 ? `${rawValue}:00` : rawValue;
    this._hass.callService("time", "set_value", {
      entity_id: slot.time,
      time: formatted,
    });
  }

  _handleSlotTempDelta(slotKey, delta) {
    if (!this._hass) return;
    const ids = this._entityIds();
    const slot = ids.slots.find((s) => s.key === slotKey);
    if (!slot) return;
    const cur = parseNumericState(this._hass.states[slot.temp]);
    if (cur === null) return;
    const next = clamp(Math.round((cur + delta) * 2) / 2, 10.0, 30.0);
    this._hass.callService("number", "set_value", {
      entity_id: slot.temp,
      value: next,
    });
  }

  _render() {
    if (!this._built) return;
    const els = this._els;
    els.title.textContent = this._config.title || "Lasian Eriste";

    if (!this._hass || !this._hass.states) return;
    const states = this._hass.states;
    const ids = this._entityIds();

    // Header state + emblem
    const stObj = states[ids.state];
    const stateLabel = isAvailable(stObj) ? stObj.state : "Indisponible";
    const mode = isAvailable(stObj) ? stateMode(stObj.state) : "idle";
    els.stateBadge.textContent = stateLabel;
    els.stateBadge.className = `le-badge mode-${mode}`;
    els.emblem.className = `le-emblem mode-${mode}`;

    const nextObj = states[ids.next];
    els.subtitle.textContent = isAvailable(nextObj)
      ? `Prochain créneau : ${nextObj.state}`
      : "Prochain créneau : —";

    // Ambient temperature + optional external sensor
    const ambVal = parseNumericState(states[ids.ambient]);
    els.ambientVal.textContent = formatTemp(ambVal, 1);

    if (this._config.external_temp_entity) {
      const extObj = states[this._config.external_temp_entity];
      const extNum = parseNumericState(extObj);
      const extName =
        extObj && extObj.attributes && extObj.attributes.friendly_name
          ? extObj.attributes.friendly_name
          : "Sonde ext.";
      els.extVal.textContent = `${extName} : ${formatTemp(extNum, 1)}`;
      els.extVal.classList.remove("hidden");
    } else {
      els.extVal.classList.add("hidden");
      els.extVal.textContent = "";
    }

    // Setpoint stepper
    const actualSp = parseNumericState(states[ids.setpoint]);
    if (
      this._pendingSetpoint !== null &&
      actualSp !== null &&
      Math.abs(actualSp - this._pendingSetpoint) < 0.05
    ) {
      this._pendingSetpoint = null;
      if (this._pendingSetpointTimer) {
        clearTimeout(this._pendingSetpointTimer);
        this._pendingSetpointTimer = null;
      }
    }
    const displaySp = this._pendingSetpoint !== null ? this._pendingSetpoint : actualSp;
    els.spVal.textContent = formatTemp(displaySp, 1);
    els.spVal.classList.toggle("pending", this._pendingSetpoint !== null);
    els.spMinus.disabled = displaySp === null || displaySp <= 10.0;
    els.spPlus.disabled = displaySp === null || displaySp >= 30.0;

    // Flue temperature & bar
    const flueObj = states[ids.flue];
    const flueVal = parseNumericState(flueObj);
    els.flueVal.textContent = flueVal !== null ? `${Math.round(flueVal)} °C` : "—";
    if (flueVal !== null) {
      const pct = clamp(((flueVal - FLUE_MIN) / (FLUE_MAX - FLUE_MIN)) * 100, 0, 100);
      els.flueCursor.style.left = `${pct.toFixed(2)}%`;
      els.flueCursor.classList.remove("hidden");
    } else {
      els.flueCursor.classList.add("hidden");
    }

    const flueAttrs = (flueObj && flueObj.attributes) || {};
    const pollingOn = flueAttrs.polling_enabled;
    const pollSec = flueAttrs.poll_interval_s;
    if (pollingOn === false) {
      els.pollChip.textContent = "Suivi : Arrêté";
    } else if (typeof pollSec === "number" && pollSec > 0) {
      els.pollChip.textContent =
        pollSec >= 120 ? `Suivi : ${Math.round(pollSec / 60)} min` : `Suivi : ${pollSec} s`;
    } else {
      els.pollChip.textContent = "Suivi : —";
    }
    els.autoStatus.textContent = `Asservissement : ${formatAutoStatus(flueAttrs.fan_auto_status)}`;

    // Fan buttons (locked when auto-regulation is active)
    const fanAutoOn = states[ids.fanAuto]?.state === "on";
    els.fanRow.classList.toggle("locked", fanAutoOn);
    els.fanMode.textContent = fanAutoOn ? "Piloté par les fumées" : "Manuel";
    els.fanMode.classList.toggle("auto", fanAutoOn);

    const fanObj = states[ids.fan];
    const actualFan = isAvailable(fanObj) ? fanObj.state : null;
    if (this._pendingFan !== null && actualFan === this._pendingFan) {
      this._pendingFan = null;
      if (this._pendingFanTimer) {
        clearTimeout(this._pendingFanTimer);
        this._pendingFanTimer = null;
      }
    }
    const activeFan = this._pendingFan !== null ? this._pendingFan : actualFan;
    els.fanButtons.forEach((btn) => {
      const isSelected = btn.dataset.fan === activeFan;
      btn.disabled = fanAutoOn;
      btn.classList.toggle("active", isSelected);
      btn.classList.toggle("pending", isSelected && this._pendingFan !== null);
    });

    // Mode pills
    els.pillStandby.classList.toggle("active", states[ids.standby]?.state === "on");
    els.pillAuto.classList.toggle("active", fanAutoOn);
    els.pillPolling.classList.toggle("active", states[ids.polling]?.state === "on");
    els.pillSchedule.classList.toggle("active", states[ids.schedule]?.state === "on");

    // Schedule summary and rows
    const summaryParts = [];
    ids.slots.forEach((slot) => {
      const tObj = states[slot.time];
      const nObj = states[slot.temp];
      const timeStr = isAvailable(tObj) ? String(tObj.state).slice(0, 5) : "";
      const tempNum = parseNumericState(nObj);
      const input = els.slotTimes[slot.key];
      if (input && this.shadowRoot.activeElement !== input && timeStr) {
        input.value = timeStr;
      }
      if (els.slotVals[slot.key]) {
        els.slotVals[slot.key].textContent = formatTemp(tempNum, 1);
      }
      if (timeStr && tempNum !== null) {
        summaryParts.push(`${slot.label} ${timeStr} (${tempNum.toFixed(1).replace(".", ",")}°)`);
      }
    });
    els.schedSummary.textContent = summaryParts.length > 0 ? summaryParts.join(" · ") : "—";
  }
}

class LasianEristeCardEditor extends HTMLElement {
  constructor() {
    super();
    this.attachShadow({ mode: "open" });
    this._config = {};
    this._hass = null;
    this._built = false;
  }

  setConfig(config) {
    this._config = {
      title: "Lasian Eriste",
      prefix: "",
      external_temp_entity: "",
      show_schedule: false,
      ...(config || {}),
    };
    if (!this._built) this._build();
    this._syncInputs();
  }

  set hass(hass) {
    this._hass = hass;
  }

  _build() {
    this.shadowRoot.innerHTML = `
      <style>
        .ed {
          display: flex;
          flex-direction: column;
          gap: 12px;
          padding: 4px 0;
          font-family: var(--paper-font-body1_-_font-family, inherit);
        }
        label {
          display: flex;
          flex-direction: column;
          gap: 4px;
          font-size: 0.85rem;
          color: var(--primary-text-color);
        }
        label.inline {
          flex-direction: row;
          align-items: center;
          gap: 8px;
        }
        input[type="text"] {
          padding: 8px 10px;
          border-radius: 8px;
          border: 1px solid var(--divider-color, #888);
          background: var(--card-background-color, transparent);
          color: var(--primary-text-color);
          font-size: 0.9rem;
        }
        .hint {
          font-size: 0.74rem;
          color: var(--secondary-text-color);
        }
      </style>
      <div class="ed">
        <label>
          <span>Titre de la carte</span>
          <input type="text" id="ed-title" placeholder="Lasian Eriste">
        </label>
        <label>
          <span>Préfixe des entités (optionnel)</span>
          <input type="text" id="ed-prefix" placeholder="Auto-détection">
          <span class="hint">Laissez vide pour détecter automatiquement les entités Lasian Eriste.</span>
        </label>
        <label>
          <span>Sonde de température externe (optionnel)</span>
          <input type="text" id="ed-ext" placeholder="sensor.sonoff_snzb_02d_temperature">
        </label>
        <label class="inline">
          <input type="checkbox" id="ed-sched">
          <span>Déplier la programmation horaire par défaut</span>
        </label>
      </div>
    `;

    this._titleEl = this.shadowRoot.querySelector("#ed-title");
    this._prefixEl = this.shadowRoot.querySelector("#ed-prefix");
    this._extEl = this.shadowRoot.querySelector("#ed-ext");
    this._schedEl = this.shadowRoot.querySelector("#ed-sched");

    const emit = () => {
      const next = {
        ...this._config,
        title: this._titleEl.value.trim() || "Lasian Eriste",
        prefix: this._prefixEl.value.trim(),
        external_temp_entity: this._extEl.value.trim(),
        show_schedule: Boolean(this._schedEl.checked),
      };
      this._config = next;
      this.dispatchEvent(
        new CustomEvent("config-changed", {
          detail: { config: next },
          bubbles: true,
          composed: true,
        })
      );
    };

    this._titleEl.addEventListener("change", emit);
    this._prefixEl.addEventListener("change", emit);
    this._extEl.addEventListener("change", emit);
    this._schedEl.addEventListener("change", emit);
    this._built = true;
  }

  _syncInputs() {
    if (!this._built) return;
    if (this.shadowRoot.activeElement !== this._titleEl) {
      this._titleEl.value = this._config.title || "";
    }
    if (this.shadowRoot.activeElement !== this._prefixEl) {
      this._prefixEl.value = this._config.prefix || "";
    }
    if (this.shadowRoot.activeElement !== this._extEl) {
      this._extEl.value = this._config.external_temp_entity || "";
    }
    this._schedEl.checked = Boolean(this._config.show_schedule);
  }
}

if (!customElements.get(CARD_TAG)) {
  customElements.define("lasian-eriste-card", LasianEristeCard);
}
if (!customElements.get(EDITOR_TAG)) {
  customElements.define("lasian-eriste-card-editor", LasianEristeCardEditor);
}

window.customCards = window.customCards || [];
if (!window.customCards.some((c) => c.type === CARD_TAG)) {
  window.customCards.push({
    type: CARD_TAG,
    name: "Lasian Eriste — Poêle à granulés",
    description:
      "Carte dédiée au poêle Lasian Eriste : flamme animée, consigne, barre fumées V1–V6, ventilation directe et planning.",
    preview: true,
  });
}

console.info(`[lasian-eriste-card] v${CARD_VERSION}`);
